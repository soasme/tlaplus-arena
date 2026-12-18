---- MODULE ModBags ----
EXTENDS Integers, Bags
VARIABLE b
Init == b = SetToBag({1, 2})
Next == b' = IF BagCardinality(b) < 3 THEN b (+) SetToBag({1}) ELSE b
Inv == BagToSet(b) = {1, 2} /\ BagCardinality(b) \in {2, 3}
====
