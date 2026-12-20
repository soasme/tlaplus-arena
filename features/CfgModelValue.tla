---- MODULE CfgModelValue ----
CONSTANT Nil
VARIABLE x
Init == x = Nil
Next == x' = IF x = Nil THEN 0 ELSE Nil
Inv == Nil # 0 /\ Nil \notin {0, 1}
====
