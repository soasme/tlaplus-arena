---- MODULE TemporalLeadsTo ----
EXTENDS Integers
VARIABLE x
Init == x = 0
Step == x' = (x + 1) % 3
Spec == Init /\ [][Step]_x /\ SF_x(Step)
Prop == (x = 0) ~> (x = 2)
====
