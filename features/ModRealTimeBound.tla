---- MODULE ModRealTimeBound ----
EXTENDS Integers, RealTime
VARIABLE x
Init == x = 0 /\ now = 0
Spec == Init /\ RTnow(<<x>>)
====
