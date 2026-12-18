---- MODULE CfgConstraint ----
EXTENDS Integers
VARIABLE x
Init == x = 0
Next == x' = x + 1
Limit == x <= 3
====
