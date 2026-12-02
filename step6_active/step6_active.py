"""Step 6: Active state. Three tests and one gate give each person one of four states, with the reasons. The SME picks the columns and writes what each one tells."""
from datetime import date
import altair as alt
import streamlit as st
import active, engine, dpf, rulesfile, sheet_ui, viewer, charts, refresh

st.header("Step 6: Active State")
refresh.button(6)
st.write("Every person gets one of four states, each with its reason: **Active**, **Likely Active**, **Unknown** or **Likely Stale**. A person is all the records matched together in Steps 1 to 4.")
s1, f = st.session_state.get("step1"), st.session_state.get("funnel")
if not s1 or f is None or f.done < 3: st.info("Run Steps 1 to 4 first."); st.stop()
cols, rows = s1["cols"], s1["rows"]
N, cl = len(rows), f.cluster_ids()
person_of = {i: cl.get(i, f"G{i + 2}") for i in range(N)}           # a record that matched nothing is a person on its own
ran = "active" in st.session_state

# ---------- 1. the tests: the SME selects the columns and writes what each one tells ----------
st.subheader("Tests for this step")
st.caption("Select the columns, then write what each one tells. For example: 'Date of the last interaction', 'Number of interactions', 'Bounced when the value is Y', "
           "'Left when the value is Inactive', 'Role fits when the title has manager, director', 'Date the source was last updated'.")
sel = st.multiselect("Select the columns for the tests", cols, key="act_cols", disabled=ran)
has_sheet = rulesfile.sync_file() is not None
if sel and has_sheet: rulesfile.det_sync(cols, rows, sel, rulesfile.ACTIVE_SHEET)
prev = rulesfile.det_preview(sel, rulesfile.ACTIVE_SHEET) if (sel and has_sheet) else [(c, "") for c in sel]
def del_act(c):
    if has_sheet: rulesfile.det_write({}, [c], rulesfile.ACTIVE_SHEET)
    st.session_state["act_cols"] = [x for x in st.session_state.get("act_cols", []) if x != c]
if prev: collect = sheet_ui.rules_box("s6", prev, del_act, disabled=ran)
else: collect = lambda: {}
if prev and has_sheet:
    def save_act(): rulesfile.det_write(collect(), [], rulesfile.ACTIVE_SHEET); st.session_state["act_saved"] = True
    st.button("Save the rules", type="primary", disabled=ran, width="stretch", on_click=save_act, key="act_save")
    if st.session_state.pop("act_saved", False): st.success("Rules saved.")

c1, c2, c3, c4 = st.columns(4)
days = c1.number_input("Recent means within (days)", 1, 3650, 365, disabled=ran, help="A last interaction within this many days counts as engaged.")
min_count = c2.number_input("Engaged from this many interactions", 1, 1000, 1, disabled=ran)
fresh_days = c3.number_input("Source updated within (days)", 1, 3650, 180, disabled=ran, help="Only used when a column says when the source was last updated.")
as_of = c4.date_input("Count days up to", date.today(), disabled=ran)

items = [dict(column=c, instruction=(st.session_state.get(f"s6_r_{c}") or t or "").strip()) for c, t in prev]       # what is on the page now: a Save is not needed
items = [i for i in items if i["instruction"]]
interp = rulesfile.interpret_keywords(items) if items else []
built = rulesfile.build([i for i in interp if i["action"] and i["action"].startswith("Active")], dict(recent_days=days, min_count=min_count, freshness_days=fresh_days), cols) if interp else None
rules = built["active"] if built else None
for i in interp:
    if not i["action"] or not i["action"].startswith("Active"): st.warning(f"'{i['column']}': \"{i['instruction']}\" is not an active-state test. Write for example: Date of the last interaction.")
if built and not ran:
    for e in built["errors"]:
        if "Active" in e or "active" in e: st.warning(e)

# ---------- 2. run ----------
can_run = bool(rules and (rules.get("date_col") or rules.get("count_col")))
if not can_run and not ran: st.info("Select at least the column that holds the date of the last interaction (or a count of interactions) and write what it tells.")
if st.button("Run", type="primary", disabled=ran or not can_run):
    with st.spinner("Working..."):
        st.session_state["active"] = (active.decide(person_of, rows, rules, as_of), dict(rules), as_of)
    st.rerun()
if not ran: st.stop()

# ---------- 3. the result ----------
people, used, used_as_of = st.session_state["active"]
cnt = {s_: sum(1 for v in people.values() if v[0] == s_) for s_ in active.STATES}; T = max(len(people), 1)
m = st.columns(4)
for k, s_ in enumerate(active.STATES): m[k].metric(s_, f"{cnt[s_]:,}", f"{100 * cnt[s_] / T:.0f}% of {T:,} people", delta_color="off")
_, mid, _ = st.columns([1, 2, 1])                                    # one pie chart, in the middle
mid.altair_chart(charts.state_pie(cnt), width="stretch")
a, la, un, ls = (cnt[x] for x in active.STATES)                      # a funnel of the same people: all, then the ones that are not stale, then the engaged, then the active
st.altair_chart(charts.funnel_chart([("All people", len(people)), ("Not Likely Stale", a + la + un), ("Active or Likely Active", a + la), ("Active", a)]).properties(title=alt.TitleParams("From all people to the active ones (funnel)", anchor="start", fontSize=13, fontWeight="normal", offset=14)), width="stretch")

first = {p: v[2][0] for p, v in people.items()}; pcols = cols[:5]
prows = [dict(person_id=p, records=len(v[2]), state=v[0], why=v[1], **{c: rows[first[p]][c] for c in pcols}) for p, v in people.items()]
hdr = ["person_id", "records", "state", "why"] + pcols
summary = [("People", len(people))] + [(s_, cnt[s_]) for s_ in active.STATES] + [("Counted up to", str(used_as_of)), ("Tests", str({k: v for k, v in used.items() if v}))]
people_x = lambda: dpf.to_xlsx(hdr, prows, list(range(len(prows))), [], summary)          # built only when a Download button is clicked
ex = [("person_id", lambda i: person_of[i]), ("state", lambda i: people[person_of[i]][0]), ("why", lambda i: people[person_of[i]][1])]
rec_x = lambda: dpf.to_xlsx(cols, rows, list(range(N)), ex, summary)
engine.save_view("step6_people", hdr, prows, list(range(len(prows)))); engine.save_view("step6_records", cols, rows, list(range(N)), ex)
b1, b2, b3, b4 = st.columns(4)
viewer.view_button("View people", "step6_people", b1); viewer.view_button("View records", "step6_records", b2)
b3.download_button("Download people", people_x, "people_with_state.xlsx", width="stretch")
b4.download_button("Download records", rec_x, "records_with_state.xlsx", width="stretch")
