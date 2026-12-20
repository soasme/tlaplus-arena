---- MODULE CfgActionConstraintView ----
EXTENDS Integers
VARIABLES x, step
Init == x = 0 /\ step = 0
Next == \E d \in {1, 2} : x' = x + d /\ step' = step + 1
StepOk == x' <= 3
V == x
====
