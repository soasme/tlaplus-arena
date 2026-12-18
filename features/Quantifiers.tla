---- MODULE Quantifiers ----
EXTENDS Integers
VARIABLE x
Init == x = CHOOSE n \in {1, 2, 3} : n > 1
Next == \E d \in {0, 1} : x' = IF x + d <= 4 THEN x + d ELSE x
Inv == \A k \in {1, 2, 3, 4} : k <= 4 /\ x \in 2..4
====
