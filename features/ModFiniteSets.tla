---- MODULE ModFiniteSets ----
EXTENDS Integers, FiniteSets
VARIABLE s
Init == s = {}
Next == \E x \in {1, 2, 3} : s' = s \cup {x}
Inv == IsFiniteSet(s) /\ Cardinality(s) <= 3
====
