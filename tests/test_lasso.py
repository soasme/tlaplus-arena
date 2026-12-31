from arena import lasso

OUTPUT = """Error: Temporal property Live was violated.
State 1: <Initial predicate>
/\\ x = 0
/\\ s = (n1 :> <<>> @@
  n2 :> "n3")

State 2: <Next line 5>
/\\ x = 1
/\\ s = (n1 :> <<v>>)

Back to state 1: <Next line 5>
Finished checking temporal properties
"""


def test_a_lasso_is_read_with_the_state_it_loops_to():
    states, loop = lasso.lasso(OUTPUT)
    assert loop == 0 and [s["x"] for s in states] == ["0", "1"] and states[0]["s"].endswith('n2 :> "n3")')
    stutter, loop = lasso.lasso("State 1: <Initial predicate>\nx = 0\n\nState 2: Stuttering\n")
    assert loop == 0 and stutter == [{"x": "0"}]
    assert lasso.lasso("State 1: <Initial predicate>\nx = 0\n\nState 2: <Next>\nx = 1\n") is None


def test_the_module_declares_the_model_values_the_states_hold():
    states, loop = lasso.lasso(OUTPUT)
    constants = "CONSTANTS Servers = {n1, n2, n3} Nil = Nil Values = {v} Lag = 3 Max <- Bound"
    assert lasso.model_values(constants, states) == ["n1", "n2", "v"]
    text = lasso.module("M", states, loop, "Spec", ["n1"])
    assert "arena_i = 2 /\\ arena_i' = 1" in text and "EXTENDS M, TLC" in text and "CONSTANTS n1" in text


def test_a_trace_under_view_or_symmetry_is_not_judged(tmp_path):
    config = tmp_path / "M.cfg"
    for word in ("VIEW v", "SYMMETRY s"):
        config.write_text(f"SPECIFICATION Spec\nPROPERTY Live\n{word}\n")
        assert lasso.check(tmp_path, "M", config, OUTPUT, ["false"]) == ""
