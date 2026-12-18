---- MODULE Records ----
EXTENDS Integers
VARIABLE r
Init == r = [a |-> 0, b |-> FALSE]
Next == \/ r' = [r EXCEPT !.a = (r.a + 1) % 2]
        \/ r' = [r EXCEPT !.b = ~r.b]
Inv == r.a \in {0, 1} /\ r.b \in BOOLEAN
====
