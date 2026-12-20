---- MODULE ModRealTimeBound ----
EXTENDS Integers, RealTime
VARIABLES x, now
Init == x = 0 /\ now = 0
Next == x' = 1 - x /\ UNCHANGED now
Spec == Init /\ [][Next]_<<x, now>> /\ RTnow(<<x>>)
====
