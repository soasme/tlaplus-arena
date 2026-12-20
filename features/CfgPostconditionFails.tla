---- MODULE CfgPostconditionFails ----
EXTENDS Integers, TLC
VARIABLE x
Init == x = 0
Next == x' = (x + 1) % 3
Post == TLCGet("stats").distinct = 4
====
