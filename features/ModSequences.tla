---- MODULE ModSequences ----
EXTENDS Integers, Sequences
VARIABLE s
Init == s = <<>>
Next == IF Len(s) < 2 THEN s' = Append(s, Len(s) + 1)
        ELSE s' = Tail(s) \o SubSeq(s, 1, 1)
Inv == Len(SelectSeq(s, LAMBDA e: e > 0)) = Len(s) /\ (s = <<>> \/ Head(s) \in {1, 2})
====
