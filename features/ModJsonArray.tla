---- MODULE ModJsonArray ----
EXTENDS Integers, Json
VARIABLE x
Init == x = 0
Next == x' = 1 - x
Inv == ToJsonArray(<<1, TRUE, "s">>) = "[1,true,\"s\"]"
====
