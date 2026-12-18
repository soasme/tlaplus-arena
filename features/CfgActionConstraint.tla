---- MODULE CfgActionConstraint ----
EXTENDS Integers
VARIABLE x
Init == x = 0
Next == \E d \in {1, 2} : x' = x + d
StepOk == x' <= 3
====
