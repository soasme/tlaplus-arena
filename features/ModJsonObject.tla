---- MODULE ModJsonObject ----
EXTENDS Integers, Json
VARIABLE x
Init == x = 0
Next == x' = 1 - x
Inv == ToJsonObject([a |-> 1, b |-> "s"]) = "{\"a\":1,\"b\":\"s\"}"
====
