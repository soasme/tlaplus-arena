---- MODULE InstanceSub ----
EXTENDS Integers
H == INSTANCE Helper WITH N <- 3
VARIABLE x
Init == x = 0
Next == x' = H!Inc(x)
Inv == x \in 0..2
====
