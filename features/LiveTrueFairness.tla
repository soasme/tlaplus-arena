---- MODULE LiveTrueFairness ----
EXTENDS Integers
VARIABLE x
Init == x = 0
Step == x < 2 /\ x' = x + 1
Spec == Init /\ [][Step]_x /\ TRUE /\ WF_x(Step)
Prop == <>(x = 2)
====
