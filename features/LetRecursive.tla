---- MODULE LetRecursive ----
EXTENDS Integers
RECURSIVE Sum(_)
Sum(n) == IF n <= 0 THEN 0 ELSE n + Sum(n - 1)
VARIABLE x
Init == x = 0
Next == LET nxt == IF x < 3 THEN x + 1 ELSE x IN x' = nxt
Inv == Sum(x) = (x * (x + 1)) \div 2
====
