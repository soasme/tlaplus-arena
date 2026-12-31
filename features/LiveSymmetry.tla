---- MODULE LiveSymmetry ----
EXTENDS FiniteSets, TLC
CONSTANT S
VARIABLE done
Sym == Permutations(S)
Init == done = {}
Step == \E p \in S \ done : done' = done \cup {p}
Spec == Init /\ [][Step]_done /\ WF_done(Step)
Prop == <>(done = S)
====
