'use strict';
const HEADERS=['record_id','business_name','country','email'];
const REQUIRED=HEADERS.slice(0,3);
const ISSUE={
 width:['Record','Expected the same number of fields as the header.'],
 empty_name:['Business name','Enter a business name.'],
 long_name:['Business name','Use no more than 120 characters.'],
 id:['Record ID','Use 4–24 letters, numbers, or hyphens; start with a letter or number.'],
 country:['Country','Use Kenya (KE), Tanzania (TZ), or Burundi (BI).'],
 duplicate:['Record ID + country','This key appears more than once. Verify the original records; no copy was selected.'],
 email:['Email','Fix the address format or leave this optional field blank.'],
 formula:['Business name','Starts with a spreadsheet formula character. Verify and correct before import.']
};
function parseCsv(input){
 const s=input.replace(/^\uFEFF/,'');const rows=[];
 let row=[], field='', mode='start', touched=false;
 function fieldEnd(){row.push(field);field='';mode='start';}
 function rowEnd(){fieldEnd();rows.push(row);row=[];touched=false;if(rows.length>10001) throw new Error('Use at most 10,000 data records.');}
 for(let i=0;i<s.length;i++){
  const c=s[i];touched=true;
  if(mode==='quoted'){
   if(c==='"'){if(s[i+1]==='"'){field+='"';i++;}else mode='closed';}
   else field+=c;
   continue;
  }
  if(c===','){fieldEnd();continue;}
  if(c==='\r'||c==='\n'){if(c==='\r'&&s[i+1]==='\n')i++;rowEnd();continue;}
  if(mode==='closed')throw new Error('Unexpected text after a closing quote in CSV record '+(rows.length+1)+'.');
  if(c==='"'){if(mode!=='start')throw new Error('Unexpected quote in CSV record '+(rows.length+1)+'.');mode='quoted';continue;}
  field+=c;mode='plain';
 }
 if(mode==='quoted')throw new Error('An opening quote has no closing quote in CSV record '+(rows.length+1)+'.');
 if(touched||row.length)rowEnd();
 return rows;
}
function checkCsv(text){
 if(typeof text!=='string'||text.length>1_000_000)throw new Error('Use a UTF-8 CSV under 1 MB.');
 const rows=parseCsv(text);
 if(!rows.length)throw new Error('The file is empty. Start with the CSV template.');
 const keys=rows[0].map(x=>x.trim().toLowerCase());
 if(keys.some(x=>!x)||new Set(keys).size!==keys.length)throw new Error('Column names cannot be blank or repeated.');
 const missing=REQUIRED.filter(x=>!keys.includes(x));
 if(missing.length) throw new Error('Missing required columns: '+missing.join(', ')+'.');
 const counts=new Map(), results=[];let ignored=0;
 for(const [i,raw] of rows.slice(1).entries()){
  if(raw.length===1&&!raw[0].trim()){ignored++;continue;}
  const record=i+2, issues=[];
  if(raw.length!==keys.length){results.push({record,issues:['width'],row:null,key:null});continue;}
  const get=k=>keys.includes(k)?raw[keys.indexOf(k)].trim():'';
  const id=get('record_id').toUpperCase(), name=get('business_name').replace(/\s+/g,' '), email=get('email');
  const cc={
    KE:'KE',KENYA:'KE',TZ:'TZ',TANZANIA:'TZ',BI:'BI',BURUNDI:'BI'
  }[get('country').toUpperCase()];
  const validCountry=['KE','TZ','BI'].includes(cc);
  const validId=/^[A-Z0-9][A-Z0-9-]{3,23}$/.test(id);
  if(!validId)issues.push('id');if(!validCountry)issues.push('country');
  if(!name)issues.push('empty_name');else if(name.length>120)issues.push('long_name');
  if(/^[=+\-@]/.test(name))issues.push('formula');
  if(email&&(!/^[\p{L}\p{N}][^@\s,;"<>]*@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/u.test(email)||email.length>254))issues.push('email');
  const key=validCountry&&validId?cc+'|'+id:null;
  if(key)counts.set(key,(counts.get(key)||0)+1);
  results.push({record,issues,row:[id,name,validCountry?cc:'',email],key});
 }
 for(const x of results)if(x.key&&counts.get(x.key)>1)x.issues.push('duplicate');
 const accepted=results.filter(x=>!x.issues.length), held=results.filter(x=>x.issues.length);
 return {total:results.length,accepted,held,ignored,
  reasons:held.reduce((n,x)=>n+x.issues.length,0),
  extraColumns:keys.filter(x=>!HEADERS.includes(x)).length};
}
function encodeCsv(rows){
 return rows.map(row=>row.map(value=>{
   const s=String(value);return /[",\r\n]/.test(s)?'"'+s.replace(/"/g,'""')+'"':s;
 }).join(',')).join('\r\n')+'\r\n';
}
const template=()=>encodeCsv([HEADERS]);
const acceptedCsv=r=>encodeCsv([HEADERS,...r.accepted.map(x=>x.row)]);
const heldCsv=r=>encodeCsv([['source_record','field','issue_code','next_action'],...r.held.flatMap(x=>x.issues.map(c=>[x.record,ISSUE[c][0],c,ISSUE[c][1]]))]);
if(typeof module!=='undefined')module.exports={parseCsv,checkCsv,encodeCsv,template,acceptedCsv,heldCsv,ISSUE};
