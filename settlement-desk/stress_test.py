"""Independent movie-script-style scenarios for Settlement Desk. Python stdlib only."""
import argparse
import csv
import hashlib
import json
import random
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path
from time import perf_counter

SALES = "sale_id sale_date store_id payment_ref expected_minor currency".split()
EVENTS = "event_id posted_date store_id payment_ref gross_minor fee_minor net_minor currency".split()
OUTPUTS = ["decisions.csv", "links.csv", "exceptions.csv", "summary.json"]

def dump(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")

def write(path, columns, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

def read(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))

def generate(folder, seed, blocks):
    rng = random.Random(seed)
    records = {"sale": [], "event": []}
    def sale(case, sid, ref, amount, state, exc="", day="01", store="S1", cur="KES"):
        row = dict(zip(SALES, (sid, "2026-12-"+day, store, ref, amount, cur)))
        entry = [case, row, state, exc, None]
        records["sale"].append(entry)
        return sid
    def event(case, eid, ref, amount, state, exc="", link=None, day="03", store="S1", bad=False, cur="KES"):
        fee = 17
        row = dict(zip(EVENTS, (eid, "2026-12-"+day, store, ref, amount, fee, amount-fee+bad, cur)))
        records["event"].append([case, row, state, exc, link])
    for i in range(blocks):
        p = f"{i:06}-"
        n = rng.randint(1500, 100000)
        kind = rng.choices(["exact","split","partial","overpaid","pending","overdue","orphan",
                            "duplicate-event","duplicate-sale","ambiguous","timing","reversal",
                            "bad-math","store","zeros","cutoff"], [38,11]+[4]*14)[0]
        def s(sfx, ref, state, exc="", day="01", store="S1", amount=n):
            return sale(kind,p+sfx,p+ref,amount,state,exc,day,store)
        def e(sfx, ref, state, exc="", link=None, day="03", store="S1", amount=n, bad=False):
            event(kind,p+sfx,p+ref,amount,state,exc,link,day,store,bad)
        if kind == "exact":
            e("E","R","matched",link=s("A","R","exact"))
        elif kind == "split":
            a = s("A","R","exact"); k = rng.randint(100,n-100)
            e("E","R","matched",link=a,amount=k); e("F","R","matched",link=a,amount=n-k)
        elif kind == "partial":
            e("E","R","matched",link=s("A","R","partial","SALE_PARTIAL"),amount=n-50)
        elif kind == "overpaid":
            e("E","R","matched",link=s("A","R","overpaid","SALE_OVERPAID"),amount=n+50)
        elif kind == "pending":
            s("A","R","pending",day="03")
        elif kind == "overdue":
            s("A","R","overdue_unmatched","SALE_OVERDUE_UNMATCHED")
        elif kind == "orphan":
            e("E","R","orphan","EVENT_ORPHAN")
        elif kind == "duplicate-event":
            s("A","R","overdue_unmatched","SALE_OVERDUE_UNMATCHED")
            for _ in range(2): e("E","R","quarantined","EVENT_QUARANTINED")
        elif kind == "duplicate-sale":
            s("A","R","quarantined","SALE_QUARANTINED"); s("A","Q","quarantined","SALE_QUARANTINED")
            e("E","R","held_quarantined_sale","EVENT_HELD_QUARANTINED_SALE")
        elif kind == "ambiguous":
            for suffix in "AB": s(suffix,"R","needs_review","SALE_NEEDS_REVIEW")
            e("E","R","held_ambiguous_key","EVENT_HELD_AMBIGUOUS_KEY")
        elif kind == "timing":
            s("A","R","excluded_after_cutoff",day="06")
            e("E","R","held_timing_anomaly","EVENT_HELD_TIMING_ANOMALY")
        elif kind == "reversal":
            a = s("A","R","exact")
            e("E","R","matched",link=a)
            e("F","R","excluded_reversal","EVENT_REVERSAL_OUT_OF_SCOPE",amount=-n)
        elif kind == "bad-math":
            s("A","R","overdue_unmatched","SALE_OVERDUE_UNMATCHED")
            e("E","R","quarantined","EVENT_QUARANTINED",bad=True)
        elif kind == "store":
            a = s("A","R","exact"); b = s("B","R","exact",store="S2")
            e("E","R","matched",link=a); e("F","R","matched",link=b,store="S2")
        elif kind == "zeros":
            a = s("A","001","exact"); b = s("B","1","exact")
            e("E","001","matched",link=a); e("F","1","matched",link=b)
        elif kind == "cutoff":
            s("A","R","pending",day="04"); e("E","R","excluded_future_dated",day="06")
    truth = {"seed":seed,"blocks":blocks,"decisions":[],"links":[],"exceptions":[]}
    for entries in records.values(): rng.shuffle(entries)
    sale_rows = {str(entry[1]["sale_id"]):str(i) for i,entry in enumerate(records["sale"],2)
                 if entry[2] != "quarantined"}
    folder.mkdir(parents=True,exist_ok=True)
    for typ, cols, name in [("sale",SALES,"sales.csv"),("event",EVENTS,"settlements.csv")]:
        write(folder/name,cols,[entry[1] for entry in records[typ]])
        for i,(case,row,state,exc,link) in enumerate(records[typ],2):
            key=[typ,str(i)]
            truth["decisions"].append({"key":key,"id":row[typ+"_id"],"state":state,"case":case})
            if exc: truth["exceptions"].append(key+[exc])
            if link: truth["links"].append([str(i),sale_rows[link],str(row["gross_minor"]),str(row["fee_minor"]),str(row["net_minor"])])
    dump(folder/"answers.json",truth)
    return truth

def score(folder, truth):
    oracle={tuple(x["key"]):x for x in truth["decisions"]}
    expected=Counter((x["key"][0],x["key"][1],x["id"],x["state"]) for x in truth["decisions"])
    decisions=Counter((x["record_type"],x["source_row"],x["record_id"],x["disposition"]) for x in read(folder/"decisions.csv"))
    links=Counter(tuple(x[k] for k in ("event_source_row","sale_source_row","allocated_gross_minor","fee_minor","net_minor"))
                  for x in read(folder/"links.csv"))
    exceptions=Counter((x["record_type"],x["source_row"],x["exception_type"]) for x in read(folder/"exceptions.csv"))
    measures={}
    def compare(label,want,got,pick):
        by=defaultdict(Counter)
        for name,values in [("expected",want),("actual",got),("matched",want&got),("missed",want-got),("unexpected",got-want)]:
            for x,count in values.items():
                case=oracle.get(pick(x),{}).get("case","unknown")
                by[case][name]+=count
        m={"expected":sum(want.values()),"actual":sum(got.values()),"matched":sum((want&got).values()),
           "missed":sum((want-got).values()),"unexpected":sum((got-want).values()),
           "by_case":{k:{n:v[n] for n in ("expected","actual","matched","missed","unexpected")} for k,v in sorted(by.items())}}
        for name,z in [("missing_example",want-got),("unexpected_example",got-want)]:
            if z:
                row=next(iter(z)); m[name]={"output_key":row,"source":oracle.get(pick(row))}
        measures[label]=m
    compare("decisions",expected,decisions,lambda x:x[:2])
    compare("links",Counter(map(tuple,truth["links"])),links,lambda x:("event",x[0]))
    compare("exceptions",Counter(map(tuple,truth["exceptions"])),exceptions,lambda x:x[:2])
    flagged_keys={x[:2] for x in exceptions}
    true_keys={tuple(x[:2]) for x in truth["exceptions"]}
    measures["clean_rows_wrongly_flagged"]={"count":len(flagged_keys-true_keys),"clean_rows":len(oracle)-len(true_keys)}
    return measures

def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()

def run(folder, seed, blocks):
    fixture=folder/"fixture"; a=folder/"first"; b=folder/"rerun"
    truth=generate(fixture,seed,blocks)
    hashes={n:digest(fixture/n) for n in ("sales.csv","settlements.csv","answers.json")}
    # Regenerate separately to verify the generator, not just the reconciler.
    generate(folder/"regenerated",seed,blocks)
    assert all(digest(folder/"regenerated"/n)==v for n,v in hashes.items())
    def engine(out):
        t=perf_counter()
        subprocess.run([sys.executable,"-m","settlement_desk","--sales",str(fixture/"sales.csv"),
                        "--settlements",str(fixture/"settlements.csv"),"--as-of","2026-12-05",
                        "--out",str(out)],check=True,capture_output=True,text=True)
        return round(perf_counter()-t,4)
    clocks=[engine(a),engine(b)]
    assert all(digest(a/n)==digest(b/n) for n in OUTPUTS)
    assert all(digest(fixture/n)==v for n,v in hashes.items())
    result=score(a,truth)
    # Negative control: corrupt only the copy; must score one extra and one missing allocation.
    mutant=read(b/"links.csv")
    mutant[0]["sale_source_row"]="99999999"
    write(b/"links.csv",list(mutant[0]),mutant)
    neg=score(b,truth)["links"]; clean=result["links"]
    assert neg["missed"]==clean["missed"]+1 and neg["unexpected"]==clean["unexpected"]+1
    summary={"seed":seed,"blocks":blocks,"sales":len(read(fixture/"sales.csv")),
             "settlements":len(read(fixture/"settlements.csv")),"run_seconds":clocks,
             "deterministic":True,"negative_control":{"added_false_links":1,"added_missing_links":1},
             "currency":"KES","score":result}
    dump(folder/"score.json",summary)
    print(json.dumps({**summary,"score":{k:{p:v for p,v in s.items() if p!="by_case"} for k,s in result.items()}},indent=2))
    return int(any(m.get("missed",0) or m.get("unexpected",0) for m in result.values()))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--seed",type=int,required=True)
    p.add_argument("--blocks",type=int,default=10000)
    ns=p.parse_args()
    if ns.blocks<100: p.error("use at least 100 blocks")
    sys.exit(run(ns.out,ns.seed,ns.blocks))
