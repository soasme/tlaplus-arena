---- MODULE Sets ----
EXTENDS Integers
VARIABLE s
Init == s = {}
Next == \E t \in SUBSET {1, 2} : s' = UNION {s, {x \in t : x > 0}}
Inv == s \in SUBSET {y * 1 : y \in {1, 2}}
====
