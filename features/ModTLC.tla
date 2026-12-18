---- MODULE ModTLC ----
EXTENDS Integers, Sequences, TLC
VARIABLE f
Init == f = (1 :> 2) @@ (2 :> 1)
Next == f' = [i \in {1, 2} |-> f[3 - i]]
Inv == SortSeq(<<f[1], f[2]>>, <) = <<1, 2>> /\ f \in Permutations({1, 2})
====
