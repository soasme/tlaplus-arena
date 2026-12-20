---- MODULE LiveEventuallyAlwaysFails ----
EXTENDS Integers
VARIABLE x
Init == x = 0
Toggle == x' = 1 - x
Spec == Init /\ [][Toggle]_x /\ WF_x(Toggle)
Prop == <>[](x = 1)
====
