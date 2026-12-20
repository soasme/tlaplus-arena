---- MODULE ModTLCExt ----
EXTENDS Integers, TLCExt
VARIABLE x
Init == x = 0
Next == x' = (x + 1) % 2
Inv == AssertEq(x + 1, x + 1) /\ TLCNoOp(x) = x
====
