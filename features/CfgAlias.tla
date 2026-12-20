---- MODULE CfgAlias ----
EXTENDS Integers
VARIABLE x
Init == x = 0
Next == x' = (x + 1) % 2
Alias == [x |-> x, parity |-> x % 2]
====
