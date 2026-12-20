---- MODULE LiveNoFairness ----
EXTENDS Integers
VARIABLE x
Init == x = 0
Step == x < 1 /\ x' = x + 1
Spec == Init /\ [][Step]_x
Prop == <>(x = 1)
====
