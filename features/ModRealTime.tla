---- MODULE ModRealTime ----
EXTENDS Integers, RealTime
VARIABLES x, now
Init == x = 0 /\ now = 0
Next == x' = 1 - x /\ UNCHANGED now
====
