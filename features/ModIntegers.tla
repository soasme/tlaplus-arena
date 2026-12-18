---- MODULE ModIntegers ----
EXTENDS Integers
VARIABLE x
Init == x = -2
Next == x' = IF x < 2 THEN x + 1 ELSE -2
Inv == ((x * 2) \div 2 = x) /\ ((x + 10) % 5 \in 0..4)
====
