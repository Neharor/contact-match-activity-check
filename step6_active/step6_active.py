"""Step 6: Active-state score. Three tests and one gate give each person one of four states, with the reasons. The user chooses the tests."""
from datetime import date
import pandas as pd
import streamlit as st
import active, engine, dpf, rulesfile, viewer

st.header("Step 6: Active State")
st.write("Every person gets one of four states, each with its reasons: **Active**, **Likely Active**, **Unknown** or **Likely Stale**. "
         "A person is all the records matched together. You choose how each test is measured; nothing is chosen for you.")
s1, f = st.session_state.get("step1"), st.session_state.get("funnel")
if not s1 or f is None or f.done < 3: st.info("Run Steps 1 to 4 first. Step 5 (Steward Review) is optional."); st.stop()
cols, rows = s1["cols"], s1["rows"]
N, cl = len(rows), f.cluster_ids()
person_of = {i: cl.get(i, f"G{i + 2}") for i in range(N)}           # records Step 1 removed are people on their own
st.subheader("1. Tests")
_p = st.session_state.get("rules_parsed")
file_rules, file_err = (_p["active"], _p["errors"]) if _p else (None, [])
from_file = file_rules is not None
if from_file:
    st.success("The tests come from the rules you wrote in Step 1 (the columns marked 'Active: ...').")
    for e_ in file_err: st.warning(e_)
    st.dataframe(pd.DataFrame([(k, ", ".join(sorted(v)) if isinstance(v, (set, list)) else str(v)) for k, v in file_rules.items() if v not in (None, set(), [])], columns=["test setting", "value"]), hide_index=True, width="stretch")
    as_of = st.date_input("Count days up to", date.today())
    rules = file_rules
else:
    st.info("No active rules yet. In the rules workbook, write for each column what it is for, for example 'Date of the last interaction' or 'Bounced when the value is Y', then load the workbook on Step 1.")
    st.stop()

st.subheader("2. Run")
if st.button("Run", type="primary", disabled=not (rules.get("date_col") or rules.get("count_col"))):
    st.session_state["active"] = (active.decide(person_of, rows, rules, as_of), dict(rules), as_of)
if "active" in st.session_state:
    people, used, used_as_of = st.session_state["active"]
    cnt = {s: sum(1 for v in people.values() if v[0] == s) for s in active.STATES}; T = len(people)
    m = st.columns(4)
    for k, s in enumerate(active.STATES): m[k].metric(s, f"{cnt[s]:,}", f"{100 * cnt[s] / T:.0f}%", delta_color="off")
    st.caption(f"{T:,} people")
    st.bar_chart(pd.DataFrame({"people": [cnt[s] for s in active.STATES]}, index=active.STATES), horizontal=True, height=200)
    first = {p: v[2][0] for p, v in people.items()}; pcols = cols[:5]
    prows = [dict(person_id=p, records=len(v[2]), state=v[0], why=v[1], **{c: rows[first[p]][c] for c in pcols}) for p, v in people.items()]
    hdr = ["person_id", "records", "state", "why"] + pcols
    summary = [("People", T)] + [(s, cnt[s]) for s in active.STATES] + [("Counted up to", str(used_as_of)), ("Tests", str({k: v for k, v in used.items() if v}))]
    people_x = dpf.to_xlsx(hdr, prows, list(range(len(prows))), [], summary)
    ex = [("person_id", lambda i: person_of[i]), ("state", lambda i: people[person_of[i]][0]), ("why", lambda i: people[person_of[i]][1])]
    rec_x = dpf.to_xlsx(cols, rows, list(range(N)), ex, summary)
    engine.save_view("step6_people", hdr, prows, list(range(len(prows)))); engine.save_view("step6_records", cols, rows, list(range(N)), ex)
    engine.save_output(6, "people_with_state.xlsx", people_x); engine.save_output(6, "records_with_state.xlsx", rec_x)
    v = st.columns(2); viewer.view_button("View people", "step6_people", v[0]); viewer.view_button("View records", "step6_records", v[1])
    d = st.columns(2)
    d[0].download_button("Download people with their state", people_x, "people_with_state.xlsx", width="stretch")
    d[1].download_button("Download every record with its person's state", rec_x, "records_with_state.xlsx", width="stretch")
