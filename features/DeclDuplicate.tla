---- MODULE DeclDuplicate ----
VARIABLE x
VARIABLE x
Init == x = 0
Next == x' = x
====
