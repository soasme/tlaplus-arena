---- MODULE CaseIf ----
EXTENDS Integers
VARIABLE x
Init == x = 0
Next == x' = CASE x = 0 -> 1 [] x = 1 -> 2 [] OTHER -> 0
Inv == IF x = 2 THEN x > 1 ELSE x \in {0, 1}
====
