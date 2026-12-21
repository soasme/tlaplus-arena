---- MODULE ModRealTime ----
EXTENDS Integers, RealTime
VARIABLE x
Init == x = 0 /\ now = 0
Next == x' = 1 - x /\ UNCHANGED now
====
