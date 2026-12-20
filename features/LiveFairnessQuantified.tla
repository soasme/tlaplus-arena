---- MODULE LiveFairnessQuantified ----
EXTENDS Integers
VARIABLE x
Init == x = 0
Step(i) == x = i - 1 /\ x' = i
Spec == Init /\ [][\E i \in {1, 2} : Step(i)]_x /\ \A i \in {1, 2} : WF_x(Step(i))
Prop == <>(x = 2)
====
