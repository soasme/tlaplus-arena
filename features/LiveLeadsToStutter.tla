---- MODULE LiveLeadsToStutter ----
EXTENDS Integers
VARIABLE x
Init == x = 0
Step == x < 2 /\ x' = x + 1
Spec == Init /\ [][Step]_x
Prop == (x = 0) ~> (x = 2)
====
