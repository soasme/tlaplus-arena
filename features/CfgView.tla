---- MODULE CfgView ----
EXTENDS Integers
VARIABLES x, step
Init == x = 0 /\ step = 0
Next == x' = (x + 1) % 2 /\ step' = step + 1
V == x
====
