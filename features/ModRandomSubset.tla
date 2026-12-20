---- MODULE ModRandomSubset ----
EXTENDS Integers, FiniteSets, Randomization
VARIABLE x
Init == x = 0
Next == x' = 1 - x
Inv == LET s == RandomSubset(2, 1..4) IN Cardinality(s) = 2 /\ s \subseteq 1..4
====
