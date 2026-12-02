"""Step 5: the picture of Steps 1 to 4 as a funnel, and the final groups. The pairs the steps were unsure about stay in the review list."""
import pandas as pd
import streamlit as st
import viewer, dpf, engine, charts, refresh

st.header("Step 5: Review")
refresh.button(5)
st.write("How the records moved from Step 1 to Step 4, and the groups they formed.")
s1, f = st.session_state.get("step1"), st.session_state.get("funnel")
if not s1 or f is None or f.done < 3: st.info("Run Steps 1 to 4 first."); st.stop()

N, K = len(s1["rows"]), len(s1["kept"])                                  # every number comes from the steps that ran
names = {"Deterministic": "Step 2", "Probabilistic": "Step 3", "Fuzzy": "Step 4"}
funnel, table = [("All records in the file", N), ("After Step 1: candidates (the rest are skipped)", K)], [("Step 1", N, K, N - K)]
for stage, n_in, matched in f.stats:
    funnel.append((f"After {names.get(stage, stage)}: still on their own", n_in - matched)); table.append((names.get(stage, stage), n_in, matched, n_in - matched))
st.altair_chart(charts.funnel_chart(funnel), width="stretch")
st.dataframe(pd.DataFrame(table, columns=["step", "records in", "matched / kept", "passed on / skipped"]), hide_index=True, width="stretch")

cols, rows = f.cols, f.rows
cl, sz = f.cluster_ids(), f.sizes()
groups = [i for i in f.ids if sz[i] > 1]
left = f.unresolved()
m = st.columns(3)
m[0].metric("Groups", f"{len({cl[i] for i in groups}):,}"); m[1].metric("Records in groups", f"{len(groups):,}"); m[2].metric("Records with no match", f"{len(left):,}")

extra = [("group_id", lambda i: cl[i]), ("matched_by", lambda i: f.why.get(i, ""))]
engine.save_view("step5_final_groups", cols, rows, groups, extra)
engine.save_view("step5_no_match", cols, rows, left)
summary = [("Records in groups", len(groups)), ("Groups", len({cl[i] for i in groups})), ("Records with no match", len(left))]
final = lambda: dpf.to_xlsx(cols, rows, groups, extra, summary, None, [i for i in s1.get("yellow", ()) if i in set(groups)], engine.YEL)     # built only when a Download button is clicked
alone = lambda: dpf.to_xlsx(cols, rows, left, [("note", lambda i: "no step matched this record")], [("Records with no match", len(left))])
b1, b2, b3, b4 = st.columns(4)
viewer.view_button("View matched groups", "step5_final_groups", b1)
viewer.view_button("View no match", "step5_no_match", b2)
b3.download_button("Download matched groups", final, "final_groups.xlsx", width="stretch")
b4.download_button("Download no match", alone, "records_with_no_match.xlsx", width="stretch")
if st.button("Next: Step 6, Active State  →", type="primary", width="stretch", key="next_5"): st.switch_page("step6_active/step6_active.py")
