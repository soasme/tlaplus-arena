---- MODULE Depth ----
EXTENDS Naturals, FiniteSets, TLC
VARIABLE x

\* TRUE if x = "short". It only takes a moment, so that the other worker runs ahead.
Slow == Cardinality({n \in 1..200000 : x = "short"}) > 0

Init == x = "start"

Next ==
  \/ x = "start" /\ x' \in {"short", "long1"}
  \/ x = "short" /\ Slow /\ x' = "a"
  \/ x = "long1" /\ x' = "long2"
  \/ x = "long2" /\ x' = "long3"
  \/ x = "long3" /\ x' = "a"
  \/ x = "a" /\ x' = "b"
  \/ x = "b" /\ x' = "c"
  \/ x = "c" /\ x' = "bad"
  \/ x = "bad" /\ UNCHANGED x

Limit == TLCGet("level") < 7
Good == x # "bad"
====
