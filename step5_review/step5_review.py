"""Step 5: a person looks at the pairs the steps were unsure about and decides."""
import streamlit as st
import viewer, dpf, engine

st.header("Step 5: Review")
st.write("The earlier steps were unsure about these pairs. Look at each pair and decide. "
         "Pairs you mark as the same person are joined into one group; the rest stay apart.")
s1, f = st.session_state.get("step1"), st.session_state.get("funnel")
if not s1 or f is None or f.done < 3: st.info("Run Steps 1 to 3 first. Step 3 builds the review list."); st.stop()

cols, rows, roles = f.cols, f.rows, s1["roles"]
show = ([c for k in ("name", "email", "phone") for c in roles[k]] or cols)[:5]            # five columns are enough to judge a pair
pairs = {}                                                              # one entry per pair, best score first
for a, b, score, why in f.review:
    key = (min(a, b), max(a, b))
    if f.find(a) != f.find(b) and (key not in pairs or score > pairs[key][0]): pairs[key] = (score, why)
todo = sorted(pairs.items(), key=lambda kv: (-kv[1][0], kv[0]))
dec = st.session_state.setdefault("decisions", {})
OPTIONS = ["Not sure", "Same person", "Different people"]

m = st.columns(3)
m[0].metric("Pairs to review", f"{len(todo):,}"); m[1].metric("Decided", sum(1 for k in dec if k in pairs and dec[k] != "Not sure"))
m[2].metric("Shown per page", 10)
page = st.number_input("Page", 1, max(1, -(-len(todo) // 10)), 1)
def remember(key): dec[key] = st.session_state[f"dec_{key[0]}_{key[1]}"]
for (a, b), (score, why) in todo[(page - 1) * 10: page * 10]:
    with st.container(border=True):
        st.caption(f"Row {a+2} and row {b+2}  |  {why}" + (f"  |  score {score}" if score else ""))
        st.table([{"row": i + 2, **{c: rows[i][c] for c in show}} for i in (a, b)])
        st.radio("Your decision", OPTIONS, index=OPTIONS.index(dec.get((a, b), "Not sure")), horizontal=True, key=f"dec_{a}_{b}", on_change=remember, args=((a, b),))

if st.button("Apply my decisions", type="primary", disabled=not any(v != "Not sure" for v in dec.values())):
    joined = 0
    for (a, b), v in dec.items():
        if v == "Same person" and f.find(a) != f.find(b): f.union(a, b, "reviewed: same person"); joined += f.find(a) == f.find(b)
    st.session_state["review_done"] = joined
if "review_done" in st.session_state:
    cl = f.cluster_ids(); sz = f.sizes()
    rows_out = [(a + 2, b + 2, v) for (a, b), v in dec.items() if v != "Not sure"]
    decisions = dpf.to_xlsx(["row A", "row B", "decision"], [dict(zip(["row A", "row B", "decision"], r)) for r in rows_out], list(range(len(rows_out))), [], [("Pairs decided", len(rows_out)), ("Joined as the same person", st.session_state["review_done"])])
    groups = [i for i in f.ids if sz[i] > 1]
    final = dpf.to_xlsx(cols, rows, groups, [("group_id", lambda i: cl[i]), ("matched_by", lambda i: f.why.get(i, ""))], [("Records in groups", len(groups)), ("Groups", len({cl[i] for i in groups})), ("Joined by review", st.session_state["review_done"])],
                     None, [i for i in s1.get("yellow", ()) if i in set(groups)], engine.YEL)          # the 5-record example person is pale yellow
    left = f.unresolved()
    alone = dpf.to_xlsx(cols, rows, left, [("note", lambda i: "no step or review matched this record")], [("Records with no match", len(left))])
    engine.save_output(5, "review_decisions.xlsx", decisions); engine.save_output(5, "records_with_no_match.xlsx", alone); folder = engine.save_output(5, "final_groups.xlsx", final)
    st.success(f"{st.session_state['review_done']} pairs joined. {len({cl[i] for i in groups}):,} groups now.")
    m2 = st.columns(3); m2[0].metric("Groups", f"{len({cl[i] for i in groups}):,}"); m2[1].metric("Records in groups", f"{len(groups):,}"); m2[2].metric("Records with no match", f"{len(left):,}")
    engine.save_view("step5_final_groups", cols, rows, groups, [("group_id", lambda i: cl[i]), ("matched_by", lambda i: f.why.get(i, ""))])
    viewer.view_button("View all matched groups", "step5_final_groups")
    d1, d2, d3 = st.columns(3)
    d1.download_button("All matched groups", final, "final_groups.xlsx", width="stretch")
    d2.download_button("Records with no match", alone, "records_with_no_match.xlsx", width="stretch")
    d3.download_button("Your decisions", decisions, "review_decisions.xlsx", width="stretch")
