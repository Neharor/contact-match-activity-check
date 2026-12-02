"""Step 1: upload one table -> see the rules -> add columns -> run -> download two files. Hands the kept records to Step 2."""
import pathlib
import pandas as pd
import streamlit as st
import ai, charts, dpf, engine, rulesfile, sheet_ui, viewer

st.header("Step 1: Lossless Candidate Pruning")
import refresh
refresh.button(1)
st.write("Records that no approved rule can match with any other record skip the next steps. "
         "No match under your rules is lost. This does not prove a person is unique.")

SAMPLE = pathlib.Path(__file__).resolve().parent / "input" / "contact_100k.xlsx"
PLAIN = {"email": "Two records match when they share an email", "phone": "Two records match when they share a phone number",
         "name1": "Two records match when their names differ by at most one character"}
VER = 4                                                    # bump when detection changes, so old widget state is not reused

@st.cache_data(show_spinner="Reading file...")
def load(name, data): return engine.load_table(data, name)

# ---------- 1. file ----------
st.subheader("1. Your file")
up = st.file_uploader("Upload one table (.xlsx or .csv). An uploaded file is never changed.", type=["xlsx", "csv"])
if up is not None and st.session_state.get("up_id") != up.file_id:
    st.session_state.update(is_sample=False, up_id=up.file_id, src=(up.name, up.getvalue()), result=None, ai_rules=None, state_for=None)
if SAMPLE.exists() and st.button("Or try the sample file"):
    st.session_state.update(is_sample=True, src=(SAMPLE.name, SAMPLE.read_bytes()), result=None, ai_rules=None, state_for=None)
src = st.session_state.get("src")
if not src: st.stop()
name, data = src
cols, rows = load(name, data)

def start_over():                                          # no rules until the user adds them
    st.session_state.update(roles={"email": [], "phone": [], "name": []}, custom=[], namew=[], result=None, dismissed=set())
def suggest_from_columns():                                # optional: the user asks us to look at the columns and propose rules
    roles = engine.detect_roles(cols, rows)
    st.session_state.update(roles=roles, custom=[((c,), "Looks like an identifier. Tick it only if a shared value means the same person.", False)
                                                for c in engine.id_like_columns(cols, rows, roles)], namew=[], result=None, dismissed=set())
if st.session_state.get("state_for") != (name, len(rows), VER):
    start_over(); st.session_state["state_for"] = (name, len(rows), VER)
roles, custom, namew = st.session_state["roles"], st.session_state["custom"], st.session_state["namew"]

# ---------- 2. rules ----------
st.subheader("2. Rules")
chosen_cols = st.multiselect("Select the columns for the rules", cols, key="rule_file_cols")
items, srows, read_err, src_key = [], {}, [], None
sf = rulesfile.sync_file()
def load_sync():
    try: st.session_state["rules_read"] = rulesfile.read_file(rulesfile.read_sync(), cols) + (("sync", sf.stat().st_mtime),); st.session_state["rules_err"] = []
    except Exception as e: st.session_state["rules_read"] = None; st.error(f"Could not read the rules sheet: {e}")
if sf is not None:
    rulesfile.update_in_sync(cols, rows, chosen_cols)                      # the sheet is filled with the selected column names by itself
    if sf.exists():
        prev = rulesfile.sheet_preview(chosen_cols)
        def del_col(c):                                                   # the bin on a row
            rulesfile.remove_columns([c]); st.session_state["rule_file_cols"] = [x for x in st.session_state.get("rule_file_cols", []) if x != c]
        collect = sheet_ui.rules_box("s1", prev, del_col)
    def save_rules():                                                     # runs when Save the rules is clicked
        n_ = rulesfile.write_rules(collect() if sf.exists() else {})     # what was typed goes into the Excel sheet
        load_sync(); st.session_state["rules_saved_note"] = (n_, __import__("datetime").datetime.now().strftime("%H:%M:%S"))
    st.button("Save the rules", type="primary", disabled=not sf.exists(), width="stretch", on_click=save_rules)
    note = st.session_state.pop("rules_saved_note", None)
    if note and st.session_state.get("rules_read"): st.success("Rules saved.")
    elif note: st.error("The rules could not be saved. Check that the rules sheet is not open in a way that locks it, then try again.")
    if sf.exists() and "rules_read" not in st.session_state: load_sync()
else:
    rf = st.file_uploader("Upload the filled rules workbook (.xlsx)", type=["xlsx"], key="rules_up")
    if rf is not None and st.session_state.get("rules_up_id") != rf.file_id:
        try: st.session_state["rules_read"] = rulesfile.read_file(rf.getvalue(), cols) + (("file", rf.file_id),); st.session_state["rules_up_id"] = rf.file_id; st.session_state["rules_err"] = []
        except Exception as e: st.warning(f"Could not read the file: {e}")
rr = st.session_state.get("rules_read")
if rr: items, srows, read_err, src_key = rr; items = [i for i in items if i["column"] in chosen_cols]      # only the selected columns count
if items:
    use_ai = st.checkbox("Read the sentences with AI", key="rules_ai", help="Understands free wording. Only column names, your sentences and masked value shapes are sent.") if ai.available() else False
    try: interp = ai.interpret(items, engine.profile(cols, rows), rulesfile.ACTIONS) if use_ai else rulesfile.interpret_keywords(items)
    except RuntimeError as e: st.error(str(e)); interp = rulesfile.interpret_keywords(items)
    combine = st.radio("A record becomes a candidate when", rulesfile.COMBINE, horizontal=True, key="combine1", help="Any one: one rule is enough. All together: every rule must match at once.")
    sig = (name, src_key, repr(items), repr(srows), use_ai, combine)
    if st.session_state.get("rules_sig") != sig:                       # the rules apply by themselves when the SME's sheet changes
        p_ = rulesfile.build(interp, srows, cols, read_err, combine)
        roles.update(p_["roles"]); custom[:] = p_["custom"]; namew[:] = p_["namew"]
        st.session_state.update(rules_sig=sig, rules_id=sig, rules_parsed=p_, rules_err=p_["errors"], cap_v=p_["settings"]["cap"], generic_v=p_["settings"]["generic"], result=None)
    for i in interp:
        if not i["action"]: st.warning(f"Could not understand the rule for '{i['column']}': \"{i['instruction']}\". Please write it more clearly.")
for e_ in st.session_state.get("rules_err", []): st.warning(e_)

approved = {key for key, (_, role) in engine.RULES.items() if roles[role]}      # every loaded rule is used: no second list to tick
chosen = [cs for cs, _, on in custom if on]; chosen_nw = [c for c, _ in namew]
if not (approved or chosen or chosen_nw): st.caption("No rules yet. Select columns and write the rules in the sheet.")

with st.expander("Advanced settings"):
    cap = st.number_input("Ignore a value shared by more than this many records (stops phone lines and shared mailboxes from linking everyone)", 2, 10000, 50, key="cap_v")
    generic = st.checkbox("Ignore shared mailboxes like info@ and sales@", True, key="generic_v")
    verify_n = st.number_input("How many removed records to double-check against every other record (more is slower)", 10, 100000, 100)

# ---------- 3. run ----------
st.subheader("3. Run")
if st.button("Run", type="primary", disabled=not (approved or chosen or chosen_nw)):
    with st.spinner("Working..."):
        st.session_state.pop("funnel", None)                       # a new run of Step 1 means Steps 2 to 4 start again
        res = engine.run(cols, rows, roles, approved, int(cap), generic, int(verify_n), custom=chosen, name_with=chosen_nw)
        res["pink"] = engine.pink_near(res, res["yellow"])
        st.session_state["result"] = (res, sorted(approved), dict(roles), int(cap), chosen, chosen_nw)
if st.session_state.get("result"):
    r, used, used_roles, used_cap, used_custom, used_nw = st.session_state["result"]
    N, kept, removed = r["N"], r["kept"], r["removed"]
    st.session_state["step1"] = dict(cols=cols, rows=rows, roles=used_roles, kept=kept, custom=used_custom, name_with=used_nw, cap=used_cap, generic=generic, source=name, yellow=r["yellow"], prob=(st.session_state.get("rules_parsed") or {}).get("prob"), det=(st.session_state.get("rules_parsed") or {}).get("det"))
    m = st.columns(3)
    m[0].metric("Skipped: cannot match", f"{len(removed):,}", f"{100*len(removed)/N:.0f}% of {N:,}", delta_color="off")
    m[1].metric("Candidates: can match", f"{len(kept):,}", "go on to matching", delta_color="off")
    m[2].metric("Matches missed", r["bad"], f"{r['verified']:,} records double-checked", delta_color="off")
    summary = [("Input file", name), ("Records in", N), ("Possible match (goes to matching)", len(kept)), ("No possible match (removed)", len(removed)),
               ("Removed records verified by brute force", r["verified"]), ("Matches found in verification", r["bad"]),
               ("Columns used", str(used_roles)), ("Rules", ", ".join([engine.RULES[k][0] for k in used] + ["Same " + " + ".join(c) for c in used_custom] + [f"Name within 1 character AND same {c}" for c in used_nw])),
               ("Guards", f"values shared by more than {used_cap} records ignored; shared mailboxes ignored: {generic}")]
    mark = lambda i: "example person" if i in set(r["yellow"]) else ("example: cannot match" if i in set(r["pink"]) else "")
    if st.session_state.get("files1_for") is not st.session_state["result"]:         # the quick view files are written once per run
        engine.save_view("step1_kept_possible_match", cols, rows, kept, [("why kept", lambda i: ", ".join(r["res"][i])), ("example", mark)])
        engine.save_view("step1_removed_no_possible_match", cols, rows, removed, [("example", mark)])
        st.session_state["files1_for"] = st.session_state["result"]
    # the Excel files are built only when you click Download (they take several seconds on 100,000 records)
    rm = lambda: engine.to_xlsx(cols, rows, removed, lambda i: "no approved rule can match this record", summary, r["pink"], engine.PINK)
    kp = lambda: engine.to_xlsx(cols, rows, kept, lambda i: ", ".join(r["res"][i]), summary, r["yellow"], engine.YEL)
    g1, g2 = st.columns(2)                                            # a pie chart and a histogram side by side
    g1.altair_chart(charts.pie_chart(len(kept), len(removed)), width="stretch")
    g2.altair_chart(charts.dot_chart(len(kept), len(removed), "Candidates", "Skipped"), width="content")
    b1, b2, b3, b4 = st.columns(4)                                    # view and download in one compact row
    viewer.view_button("View skipped", "step1_removed_no_possible_match", b1)
    viewer.view_button("View candidates", "step1_kept_possible_match", b2)
    b3.download_button("Download skipped", rm, "step1_removed_no_possible_match.xlsx", width="stretch")
    b4.download_button("Download candidates", kp, "step1_kept_possible_match.xlsx", width="stretch")
    if st.button("Next: Step 2, Deterministic  →", type="primary", width="stretch"): st.switch_page("step2_deterministic/step2_deterministic.py")
