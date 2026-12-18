---- MODULE CfgConstants ----
CONSTANT Nodes
VARIABLE cur
Init == cur \in Nodes
Next == cur' \in Nodes
Inv == cur \in Nodes
====
