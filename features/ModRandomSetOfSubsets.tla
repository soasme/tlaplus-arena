---- MODULE ModRandomSetOfSubsets ----
EXTENDS Integers, FiniteSets, Randomization
VARIABLE x
Init == x = 0
Next == x' = 1 - x
Inv == LET ss == RandomSetOfSubsets(3, 2, 1..4) IN Cardinality(ss) <= 3 /\ \A s \in ss : Cardinality(s) <= 4 /\ s \subseteq 1..4
====
