---- MODULE Functions ----
EXTENDS Integers
VARIABLE f
Init == f = [i \in {1, 2} |-> 0]
Next == \E i \in DOMAIN f : f' = [f EXCEPT ![i] = (@ + 1) % 2]
Inv == f \in [{1, 2} -> {0, 1}]
====
