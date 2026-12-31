---- MODULE LiveEnabledFairness ----
EXTENDS Integers
VARIABLE x
Init == x = 0
Up == x < 2 /\ x' = x + 1
Reset == x = 1 /\ x' = 0
Leave == ENABLED Reset /\ Up
Spec == Init /\ [][Up \/ Reset]_x /\ WF_x(Up) /\ SF_x(Leave)
Prop == <>(x = 2)
====
