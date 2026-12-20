---- MODULE LiveStrongSufficient ----
EXTENDS Integers
VARIABLES x, done
vars == <<x, done>>
Init == x = 0 /\ done = FALSE
Toggle == x' = 1 - x /\ UNCHANGED done
Finish == x = 1 /\ done' = TRUE /\ UNCHANGED x
Spec == Init /\ [][Toggle \/ Finish]_vars /\ WF_vars(Toggle) /\ SF_vars(Finish)
Prop == <>done
====
