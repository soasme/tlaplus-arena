---- MODULE EnabledAction ----
EXTENDS Integers
VARIABLE x
Step == x < 2 /\ x' = x + 1
Init == x = 0
Next == IF ENABLED Step THEN Step ELSE UNCHANGED x
Spec == Init /\ [][Next]_x
Inv == x \in 0..2
====
