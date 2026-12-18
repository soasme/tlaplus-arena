---- MODULE CfgSymmetry ----
EXTENDS TLC
CONSTANT S
VARIABLE x
Sym == Permutations(S)
Init == x \in S
Next == x' \in S
Inv == x \in S
====
