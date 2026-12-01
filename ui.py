"""One page layout shared by Steps 2, 3 and 4."""
import pandas as pd
import streamlit as st
import charts, dpf, engine, rulesfile, sheet_ui, viewer

BLURB = {2: ("Deterministic", "Exact keys only: same email, same phone (names must not clash), or a column you added. Records that link are separated here; the rest go on."),
         3: ("Probabilistic", "Weighs the evidence across fields (email, phone, name, your columns). A high score links the records; a middle score goes to a review list; the rest go on."),
         4: ("Fuzzy", "Spelling, nicknames and Last-First order. Needs a second field to agree. Whatever is left could not be matched.")}


def demo_rows(n, f, me, cl, yellow, want=5):
    """5 examples to show for a step (each is a group of records or a review pair), starting with the people picked in Step 1.
    Step 2 and 4: the picked groups, then other groups matched in the step. Step 3: the picked records passed through,
    then the best-scoring review pairs (nothing links in Step 3 on this file)."""
    ys = set(yellow); by = {}
    for i in me: by.setdefault(cl[i], []).append(i)
    groups = sorted(by.values(), key=lambda g: (-len(g), min(g)))
    first = [g for g in groups if set(g) & ys]
    rest = [g for g in groups if g not in first]
    if n == 2: rest.sort(key=lambda g: (len(g), min(g)))                    # small groups are easier to read in a demo
    out = [i for g in (first + rest)[:want] for i in g]
    if not out:
        left = set(f.unresolved()); out = [i for i in yellow if i in left]; used = set(out); k = 1 if out else 0
        for a, b, p, _ in sorted(f.review, key=lambda x: -x[2]):
            if k >= want: break
            if a in used or b in used: continue
            out += [a, b]; used |= {a, b}; k += 1
    return sorted(out)

def stage_page(n):
    name, blurb = BLURB[n]
    st.header(f"Step {n}: {name}")
    s1 = st.session_state.get("step1")
    if n == 2: blurb = "Exact matches only, on the columns and rules your SME chooses below. Records that link are separated here; the rest go on."
    st.write(blurb)
    if not s1: st.info("Run Step 1 first. It decides which records come here."); st.stop()
    f = st.session_state.get("funnel")
    if n > 2 and (f is None or f.done < n - 2): st.info(f"Run Step {n-1} first. Its leftover records come here."); st.stop()
    ran = f is not None and f.done >= n - 1          # f.done counts finished steps among 2, 3, 4
    use_rules = None
    if n == 2 and not ran:                                              # the SME chooses the columns and writes the rules for this step, in the same Excel workbook
        st.subheader("Rules for this step")
        st.caption("Select the columns for exact matching. The SME writes the rule next to each column in the sheet, then click Save the rules.")
        dsel = st.multiselect("Select the columns for exact matching", s1["cols"], key="det_cols")
        if rulesfile.sync_file() is None: st.info("No OneDrive or Google Drive folder was found on this computer, so the rules sheet can't be used here.")
        else:
            added = rulesfile.det_sync(s1["cols"], s1["rows"], dsel) if dsel else 0
            prev = rulesfile.det_preview(dsel)
            def del_det(c):
                rulesfile.det_write({}, [c]); st.session_state["det_cols"] = [x for x in st.session_state.get("det_cols", []) if x != c]
            collect_d = sheet_ui.rules_box("s2", prev, del_det) if prev else (lambda: {})
            def save_det():
                rulesfile.det_write(collect_d(), [])
                st.session_state["det_rules"] = rulesfile.det_rules(st.session_state.get("det_cols", [])); st.session_state["det_saved"] = True
            st.button("Save the rules", type="primary", disabled=not prev, width="stretch", on_click=save_det, key="det_save")
            if st.session_state.pop("det_saved", False): st.success("Rules saved.")
        dr, dwarn = st.session_state.get("det_rules") or (None, [])
        if dsel and dr is None: dr, dwarn = rulesfile.det_rules(dsel)
        for w_ in dwarn: st.warning(w_)
        if dr:
            st.caption("Rules in use: " + "; ".join(([f"same email ({', '.join(dr['email'])})"] if dr["email"] else []) + ([f"same phone ({', '.join(dr['phone'])})"] if dr["phone"] else []) + [f"same {' + '.join(c)}" for c in dr["exact"]]))
        names_agree = st.checkbox("A shared email or phone links people only if their names do not clash", value=(s1.get("det") or {}).get("names_agree", True), key="d_names",
                                  help="Untick it to let a shared email or phone always link, even when the names differ.")
        use_rules = dict(rules=dr, names_agree=names_agree)
        if not dr: st.warning("Select the columns, write the rules in the sheet and click Save the rules.")
    if n == 3 and not ran:                                              # the SME decides how much each kind of evidence counts
        st.subheader("Weights for this step")
        st.caption("A weight says how much a kind of evidence counts. Positive = for a match, negative = against. About 8 is strong, 4 medium, 1 weak (you can also write strong, medium or weak on the agree and differ rows). Leave it empty to let the system learn it from the data.")
        srows = rulesfile.prob_sheet_rows()
        st.data_editor(pd.DataFrame(srows, columns=["setting", "value", "meaning"]), key="prob_sheet", hide_index=True, width="stretch", height=300, disabled=["setting", "meaning"],
                       column_config={"setting": st.column_config.TextColumn("evidence"), "value": st.column_config.TextColumn("weight (the SME writes this)")})
        def save_prob():
            cur = rulesfile.prob_sheet_rows(); ed = st.session_state.get("prob_sheet", {}).get("edited_rows", {})
            vals = {}
            for i, (k, v, _) in enumerate(cur):
                ch = ed.get(i) or ed.get(str(i)) or {}
                vals[k] = str(ch["value"]).strip() if "value" in ch and ch["value"] is not None else ("" if "value" in ch else v)
            rulesfile.prob_sheet_write(vals)
            p_, perr = rulesfile.prob_from_rows({k: v for k, v in vals.items() if v != ""}); st.session_state["prob_saved"] = p_; st.session_state["prob_err"] = perr; st.session_state["prob_note"] = True
        st.button("Save the weights", type="primary", on_click=save_prob, width="stretch", key="prob_save")
        if st.session_state.pop("prob_note", False): st.success("Weights saved.")
        for e_ in st.session_state.get("prob_err", []): st.warning(e_)
    if st.button("Run", type="primary", disabled=ran or (use_rules is not None and not use_rules["rules"])):
        with st.spinner("Working..."):
            if n == 2:
                f = dpf.Funnel(s1["cols"], s1["rows"], s1["roles"], s1["kept"], s1["custom"], s1["name_with"], s1["cap"], s1["generic"], s1.get("prob"), use_rules)
                rulesfile.write_setting("deterministic_names_must_agree", "Y" if use_rules["names_agree"] else "N")
                st.session_state["funnel"] = f
            if n == 3 and st.session_state.get("prob_saved") is not None: f.prob = st.session_state["prob_saved"]      # the weights the SME saved
            {2: f.deterministic, 3: f.probabilistic, 4: f.fuzzy}[n]()
            if n == 4:                                                    # the example people are picked from this funnel: no second slow run
                ex_ = tuple(dpf.pick_from_funnel(f)) or tuple(s1.get("yellow", ()))
                s1["yellow"] = ex_
                if st.session_state.get("result"): st.session_state["result"][0]["yellow"] = ex_
        ran = True
    if not ran: st.stop()
    stage, n_in, matched = f.stats[n - 2]
    left = f.unresolved(); cl = f.cluster_ids()
    m = st.columns(3)
    m[0].metric("Records in", f"{n_in:,}"); m[1].metric("Matched", f"{matched:,}", f"{100*matched/max(n_in,1):.0f}% of {n_in:,}", delta_color="off")
    m[2].metric("Passed on" if n < 4 else "Unmatched", f"{len(left):,}", "go on to the next step" if n < 4 else "no step could match them", delta_color="off")
    if n > 2: st.caption(f"{len(f.review):,} pairs are in the review list so far.")
    if n == 3 and hasattr(f, "model"):
        mo = f.model; lab = {"email": ["agree", "differ"], "phone": ["agree", "differ"], "name": ["same", "very close", "close", "different"]}
        import math
        wt = [(fl + ("" if fl in lab else " (your column)"), lab.get(fl, ["agree", "differ"])[l], round(math.log2(mo["m"][j][l] / mo["u"][j][l]), 1), "your weight" if (fl, l) in mo.get("sme", {}) else "learned from the data")
              for j, fl in enumerate(mo["fields"]) for l in range(len(mo["m"][j]))]
        with st.expander("Weights used in this step (bits: positive = for a match, negative = against)"):
            st.dataframe(pd.DataFrame(wt, columns=["field", "level", "weight", "where it came from"]), hide_index=True, width="stretch")
    cols, rows = f.cols, f.rows
    me = [i for i in f.ids if f.stage_of.get(i) == stage]
    sz_ = f.sizes(); gsz = {}
    for i in me: gsz[f.find(i)] = sz_[i]                              # the size of every group this step formed
    g1, g2 = st.columns(2)                                            # a pie chart and a histogram, like Step 1
    g1.altair_chart(charts.stage_pie(matched, len(left), name, "Passed on" if n < 4 else "Unmatched"), width="stretch")
    _h = charts.group_size_histogram(list(gsz.values()))
    if _h is not None: g2.altair_chart(_h, width="stretch")
    else: g2.caption("No groups were formed in this step.")
    summary = [("Step", f"{n}: {stage}"), ("Records in", n_in), ("Matched", matched), ("Passed on" if n < 4 else "Unmatched", len(left)), ("Pairs in review list", len(f.review))]
    fkey = (n, id(f), f.done, len(f.review))
    if st.session_state.get(f"files{n}_for") != fkey:                                    # built once per run: a click on View must not rebuild the big files
        ex = demo_rows(n, f, me, cl, s1.get("yellow", ()))                                     # about 5 records to show for this step
        got = dpf.to_xlsx(cols, rows, me, [("group_id", lambda i: cl[i]), ("matched_by", lambda i: f.why.get(i, ""))], summary, f.review if n > 2 else None, [i for i in ex if i in set(me)], engine.YEL)
        still = [i for i in ex if i in set(left)]                                             # example records that are passed on from this step
        rest = dpf.to_xlsx(cols, rows, left, [("note", lambda i: "goes to the next step" if n < 4 else "no step could match this record")], summary, f.review if n == 4 else None, still, engine.YEL)
        ids_in = sorted(set(me) | set(left))                                                    # every record that came into this step
        came = dpf.to_xlsx(cols, rows, ids_in, [("note", lambda i: "came in from the step before")], [("Step", f"{n}: {stage}"), ("Records in", n_in)], None, [i for i in ex if i in set(ids_in)], engine.YEL)
        engine.save_output(n, "records_in.xlsx", came, "input")
        folder = engine.save_output(n, f"matched_{name.lower()}.xlsx", got)
        engine.save_output(n, "passed_on.xlsx" if n < 4 else "could_not_match.xlsx", rest)
        engine.save_view(f"step{n}_matched_{name.lower()}", cols, rows, me, [("group_id", lambda i: cl[i]), ("matched_by", lambda i: f.why.get(i, ""))])
        engine.save_view(f"step{n}_passed_on" if n < 4 else f"step{n}_could_not_match", cols, rows, left)
        st.session_state[f"files{n}"] = (got, rest); st.session_state[f"files{n}_for"] = fkey
    got, rest = st.session_state[f"files{n}"]
    pn = "passed on" if n < 4 else "unmatched"                                        # the same four buttons in one row as Step 1
    b1, b2, b3, b4 = st.columns(4)
    viewer.view_button("View matched", f"step{n}_matched_{name.lower()}", b1)
    viewer.view_button(f"View {pn}", f"step{n}_passed_on" if n < 4 else f"step{n}_could_not_match", b2)
    b3.download_button("Download matched", got, f"matched_{name.lower()}.xlsx", width="stretch")
    b4.download_button(f"Download {pn}", rest, f"passed_on_{name.lower()}.xlsx" if n < 4 else "could_not_match.xlsx", width="stretch")
    NEXT = {2: ("Step 3, Probabilistic", "step3_probabilistic/step3_probabilistic.py"), 3: ("Step 4, Fuzzy", "step4_fuzzy/step4_fuzzy.py"), 4: ("Step 5, Steward Review", "step5_review/step5_review.py")}
    if st.button(f"Next: {NEXT[n][0]}  →", type="primary", width="stretch", key=f"next_{n}"): st.switch_page(NEXT[n][1])
