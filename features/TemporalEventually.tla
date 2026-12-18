---- MODULE TemporalEventually ----
EXTENDS Integers
VARIABLE x
Init == x = 0
Next == IF x < 2 THEN x' = x + 1 ELSE x' = x
Spec == Init /\ [][Next]_x /\ WF_x(Next)
Prop == <>(x = 2)
====
