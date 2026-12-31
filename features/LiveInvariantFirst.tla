---- MODULE LiveInvariantFirst ----
EXTENDS Integers
VARIABLES x, y
vars == <<x, y>>
Init == x = 0 /\ y = 0
Up == y = 0 /\ x < 3000 /\ x' = x + 1 /\ y' = 0
Spin == x = 500 /\ y' = 1 - y /\ x' = x
Done == x = 3000 /\ UNCHANGED vars
Spec == Init /\ [][Up \/ Spin \/ Done]_vars /\ WF_vars(Up \/ Spin \/ Done)
Reach == <>(x = 3000)
Inv == x # 2000
====
