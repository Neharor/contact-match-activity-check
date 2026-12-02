"""A Refresh button for every step: it clears this step and the steps after it, and keeps the steps before it."""
import streamlit as st
import dpf, engine

def funnel_roles(s1):
    """The roles for the Funnel. Names are compared in Steps 3 and 4, so when the Step 1 rules did not mark any name column, the system finds them from the data."""
    roles = {k: list(v) for k, v in s1["roles"].items()}
    if not roles.get("name"): roles["name"] = list(engine.detect_roles(s1["cols"], s1["rows"]).get("name", []))
    return roles

def reset_from(n):
    """Step 1 clears everything. Step n (2 to 4) rebuilds the work of the steps before it; Steps 5 and 6 clear only their own results."""
    ss = st.session_state
    if n <= 3:                                                                              # Refresh of Step 3 puts its weights back to 0; Refresh of a later step keeps them (Step 3 is rebuilt with them)
        for k in [k for k in ss if str(k).startswith(("pw_", "pwd_"))] + ["prob_colw", "prob_colw_warn"]: ss.pop(k, None)
    if n <= 4: ss.pop("fuzzy_colsel", None)
    ss.pop("active", None)                                                                  # Step 6 depends on every step before it
    if n == 6: return
    for k in ("review_done", "decisions"): ss.pop(k, None)                                  # so does Step 5
    if n == 5: return
    for k in range(max(n, 2), 5): ss.pop(f"files{k}", None); ss.pop(f"files{k}_for", None)
    if n == 1:
        for k in ("result", "step1", "funnel", "run_cfg"): ss.pop(k, None)
        return
    cfg, s1 = ss.get("run_cfg", {}), ss.get("step1")
    if n == 2 or not s1: ss.pop("funnel", None); return
    f = dpf.Funnel(s1["cols"], s1["rows"], funnel_roles(s1), s1["kept"], s1["custom"], s1["name_with"], s1["cap"], s1["generic"], s1.get("prob"), cfg.get(2))
    f.roles_used = True
    f.deterministic()
    if n == 4:
        if cfg.get(3) is not None: f.prob = cfg[3]
        if ss.get("prob_colw"): f.add_fields(list(ss["prob_colw"]), ss["prob_colw"])
        f.probabilistic()
    ss["funnel"] = f

def button(n):
    """A small Refresh button at the top right of every step. It keeps the earlier steps and clears this one and the ones after."""
    _, right = st.columns([6, 1])
    tip = "Start again from Step 1" if n == 1 else f"Clears Step {n} and the steps after it. The steps before it stay as they are."
    if right.button("↻ Refresh", key=f"refresh_{n}", help=tip, width="stretch"):
        with st.spinner("Refreshing..."): reset_from(n)
        st.rerun()
