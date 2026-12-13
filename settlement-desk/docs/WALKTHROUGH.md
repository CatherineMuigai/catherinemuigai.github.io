# 60 second walkthrough (as-of 2026-12-05, fictional data)

"Settlement Desk reconciles a shop's till against a mobile-money settlement export. Everything is
integer cents and every row gets a disposition I can trace to a source row.

Sale A expected 100,000. The settlement shows gross 100,000, fee 2,000, net 98,000. I match on gross,
so A is exact and the fee just explains why the net is lower.

Sale C expected 50,000 but only EV04 for 30,000 arrived. That is a real shortfall of 20,000, and I do
not net it against F's 2,000 overpayment. They stay separate.

Sale D is dated Dec 4 and its settlement EV05 posts Dec 6. At a Dec 5 cutoff EV05 is excluded, so D is
pending, not overdue, because grace runs to Dec 6. Run it at Dec 6 and the cutoff is inclusive, so D flips to exact.

EV07 has a reference no sale uses. It is an orphan, 5,000 gross. I never match on amount, so it stays
orphaned until a person decides.

Two limits: it depends on clean references, and it checks the files agree, not that cash hit a bank."

Row trail to show if asked: A is decisions.csv row for sale A, linked to EV01 in links.csv.
C is in exceptions.csv as SALE_PARTIAL 20000. D is excluded_future_dated for EV05 at Dec 5 and matched at Dec 6.
EV07 is EVENT_ORPHAN.
