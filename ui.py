"""One page layout shared by Steps 2, 3 and 4."""
import collections
import pandas as pd
import streamlit as st
import charts, dpf, engine, refresh, rulesfile, sheet_ui, viewer

BLURB = {2: ("Deterministic", "Exact keys only: same email, same phone (names must not clash), or a column you added. Records that link are separated here; the rest go on."),
         3: ("Probabilistic", "Weighs the evidence across fields (email, phone, name, your columns). A high score links the records; a middle score goes to a review list; the rest go on."),
         4: ("Fuzzy", "Spelling, nicknames and Last-First order. Needs a second field to agree. Whatever is left could not be matched.")}


def pct(a, b):
    """A share as text: whole percent normally, decimals when it is under 1% (36 of 100,000 is 0.04%, not 0%)."""
    v = 100 * a / max(b, 1)
    return f"{v:.0f}%" if v >= 1 or v == 0 else f"{v:.2f}%" if v >= 0.01 else "<0.01%"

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
    refresh.button(n)
    if not s1: st.info("Run Step 1 first. It decides which records come here."); st.stop()
    f = st.session_state.get("funnel")
    if f is not None and (type(f) is not dpf.Funnel or not getattr(f, "roles_used", False)):                      # this session still holds work done by older code: rebuild it with the current code
        with st.spinner("The code was updated, so this step is being rebuilt..."): refresh.reset_from(min(n, 4))
        f = st.session_state.get("funnel")
        st.info("The code was updated, so this step was reset. Run it again.")
    if n > 2 and (f is None or f.done < n - 2): st.info(f"Run Step {n-1} first. Its leftover records come here."); st.stop()
    ran = f is not None and f.done >= n - 1          # f.done counts finished steps among 2, 3, 4
    use_rules = None
    if n == 2:                                              # the SME chooses the columns and writes the rules for this step, in the same Excel workbook
        st.subheader("Rules for this step")
        st.caption("Select the columns for exact matching. The SME writes the rule next to each column in the sheet, then click Save the rules.")
        dsel = st.multiselect("Select the columns for exact matching", s1["cols"], key="det_cols", disabled=ran)
        if rulesfile.sync_file() is None: st.info("No OneDrive or Google Drive folder was found on this computer, so the rules sheet can't be used here.")
        else:
            added = rulesfile.det_sync(s1["cols"], s1["rows"], dsel) if dsel else 0
            prev = rulesfile.det_preview(dsel)
            def del_det(c):
                rulesfile.det_write({}, [c]); st.session_state["det_cols"] = [x for x in st.session_state.get("det_cols", []) if x != c]
            collect_d = sheet_ui.rules_box("s2", prev, del_det, disabled=ran) if prev else (lambda: {})
            def save_det():
                rulesfile.det_write(collect_d(), [])
                st.session_state["det_rules"] = rulesfile.det_rules(st.session_state.get("det_cols", [])); st.session_state["det_saved"] = True
            st.button("Save the rules", type="primary", disabled=not prev or ran, width="stretch", on_click=save_det, key="det_save")
            if st.session_state.pop("det_saved", False): st.success("Rules saved.")
        dr, dwarn = st.session_state.get("det_rules") or (None, [])
        if dsel and dr is None: dr, dwarn = rulesfile.det_rules(dsel)
        for w_ in dwarn: st.warning(w_)
        if dr:
            st.caption("Rules in use: " + "; ".join(([f"same email ({', '.join(dr['email'])})"] if dr["email"] else []) + ([f"same phone ({', '.join(dr['phone'])})"] if dr["phone"] else []) + [f"same {' + '.join(c)}" for c in dr["exact"]]))
        names_agree = st.checkbox("A shared email or phone links people only if their names do not clash", value=(s1.get("det") or {}).get("names_agree", True), key="d_names", disabled=ran,
                                  help="Untick it to let a shared email or phone always link, even when the names differ.")
        combine = st.radio("Two records are linked when", rulesfile.COMBINE, horizontal=True, key="combine2", disabled=ran, help="Any one: one rule is enough. All together: every rule must match at once.")
        dr = rulesfile.det_combine(dr, combine)
        use_rules = dict(rules=dr, names_agree=names_agree)
        if not dr: st.warning("Select the columns, write the rules in the sheet and click Save the rules.")
    if n == 3:                                              # the SME decides how much each kind of evidence counts
        st.subheader("Columns and their weights")
        st.caption("Select the columns, then set a weight for each with the + and - buttons, from 0 to 1. "
                   "A higher weight means: when the value is the same it counts strongly for a match, and when it differs it counts against. Email, phone and name are weighed by the system from the data.")
        psel = st.multiselect("Select the columns that count as evidence", s1["cols"], key="prob_cols", disabled=ran)
        if rulesfile.sync_file() is not None and psel:
            rulesfile.det_sync(s1["cols"], s1["rows"], psel, rulesfile.PROB_COLS_SHEET)
            pprev = rulesfile.det_preview(psel, rulesfile.PROB_COLS_SHEET)
            def del_p(c):
                rulesfile.det_write({}, [c], rulesfile.PROB_COLS_SHEET); st.session_state["prob_cols"] = [x for x in st.session_state.get("prob_cols", []) if x != c]
            pw = {}                                                          # one row per column: its name, a number box with + and - (0 to 1), and a bin
            with st.container(height=min(70 + 62 * len(pprev), 300)):
                for c_, t_ in pprev:
                    a_, b_, d_ = st.columns([5, 3, 1], vertical_alignment="center")
                    a_.markdown(f"**{c_}**")
                    pw[c_] = b_.number_input(f"weight of {c_}", 0.0, 1.0, 0.0, 0.1, format="%.1f", key=f"pw_{c_}", label_visibility="collapsed", disabled=ran)      # every weight starts at 0: nothing counts until the SME raises it
                    d_.button("🗑️", key=f"pwd_{c_}", on_click=del_p, args=(c_,), help="Remove this column", disabled=ran)
            collect_p = lambda: {c: f"+{v:.1f}" for c, v in pw.items()}
            def save_pc():
                rulesfile.det_write(collect_p(), [], rulesfile.PROB_COLS_SHEET)
                st.session_state["prob_colw"], st.session_state["prob_colw_warn"] = rulesfile.prob_col_weights(st.session_state.get("prob_cols", [])); st.session_state["prob_colw_note"] = True
            st.button("Save the column weights", type="primary", disabled=not pprev or ran, width="stretch", on_click=save_pc, key="pc_save")
            if st.session_state.pop("prob_colw_note", False): st.success("Column weights saved.")
            for e_ in st.session_state.get("prob_colw_warn", []): st.warning(e_)
    if n == 4:                                              # the SME decides how strict the name test is
        st.subheader("Settings for this step")
        st.caption("Names that look alike link two records only when the SME's rules here are met. Change a value, then click Save the settings.")
        frows = rulesfile.fuzzy_sheet_rows()
        st.data_editor(pd.DataFrame(frows, columns=["setting", "value", "meaning"]), key="fuzzy_sheet", hide_index=True, width="stretch", disabled=True if ran else ["setting", "meaning"],
                       column_config={"setting": st.column_config.TextColumn("setting"), "value": st.column_config.TextColumn("value (the SME writes this)")})
        def save_fuzzy():
            ed = st.session_state.get("fuzzy_sheet", {}).get("edited_rows", {}); vals = {}
            for i, (k, v, _) in enumerate(frows):
                ch = ed.get(i) or ed.get(str(i)) or {}; vals[k] = str(ch["value"]).strip() if ch.get("value") is not None else v
            rulesfile.prob_sheet_write(vals)
            st.session_state["fuzzy_cfg"], st.session_state["fuzzy_err"] = rulesfile.fuzzy_from_rows(vals); st.session_state["fuzzy_note"] = True
        st.button("Save the settings", type="primary", disabled=ran, on_click=save_fuzzy, width="stretch", key="fuzzy_save")
        if st.session_state.pop("fuzzy_note", False): st.success("Settings saved.")
        for e_ in st.session_state.get("fuzzy_err", []): st.warning(e_)
        st.subheader("Second fields")
        st.caption("Select the columns that count as a second field when they agree (for example the company or the city column). Leave the box empty (it counts), or write 'not used' to leave a column out.")
        fsel = st.multiselect("Select the second-field columns", s1["cols"], key="fuzzy_cols", disabled=ran)
        if rulesfile.sync_file() is not None and fsel:
            rulesfile.det_sync(s1["cols"], s1["rows"], fsel, rulesfile.FUZZY_COLS_SHEET)
            fprev = rulesfile.det_preview(fsel, rulesfile.FUZZY_COLS_SHEET)
            def del_f(c):
                rulesfile.det_write({}, [c], rulesfile.FUZZY_COLS_SHEET); st.session_state["fuzzy_cols"] = [x for x in st.session_state.get("fuzzy_cols", []) if x != c]
            collect_f = sheet_ui.rules_box("s4", fprev, del_f, disabled=ran) if fprev else (lambda: {})
            def save_fc():
                rulesfile.det_write(collect_f(), [], rulesfile.FUZZY_COLS_SHEET)
                st.session_state["fuzzy_colsel"] = rulesfile.fuzzy_columns(st.session_state.get("fuzzy_cols", [])); st.session_state["fuzzy_col_note"] = True
            st.button("Save the second fields", type="primary", disabled=not fprev or ran, width="stretch", on_click=save_fc, key="fc_save")
            if st.session_state.pop("fuzzy_col_note", False): st.success("Second fields saved.")
    if st.button("Run", type="primary", disabled=ran or (use_rules is not None and not use_rules["rules"])):
        with st.spinner("Working..."):
            if n == 2:
                f = dpf.Funnel(s1["cols"], s1["rows"], refresh.funnel_roles(s1), s1["kept"], s1["custom"], s1["name_with"], s1["cap"], s1["generic"], s1.get("prob"), use_rules)
                rulesfile.write_setting("deterministic_names_must_agree", "Y" if use_rules["names_agree"] else "N")
                f.roles_used = True                                                          # marks a funnel built with the name columns found
                st.session_state["funnel"] = f
                st.session_state.setdefault("run_cfg", {})[2] = use_rules                  # what Refresh needs to rebuild this step later
            if n == 3:                                                                       # the columns and weights on the page when Run is clicked (a Save is not needed)
                live = {c: rulesfile.parse_weight(f"+{st.session_state[f'pw_{c}']}") for c in st.session_state.get("prob_cols", []) if st.session_state.get(f"pw_{c}")}
                live = {c: w for c, w in live.items() if w}
                if live: st.session_state["prob_colw"] = live
                if st.session_state.get("prob_colw"): f.add_fields(list(st.session_state["prob_colw"]), st.session_state["prob_colw"])
            if n == 4:                                                                       # the second fields on the page when Run is clicked (a Save is not needed)
                fc = rulesfile.fuzzy_columns(st.session_state.get("fuzzy_cols", [])) if st.session_state.get("fuzzy_cols") else []
                if fc: st.session_state["fuzzy_colsel"] = fc
                if st.session_state.get("fuzzy_colsel"): f.add_fields(st.session_state["fuzzy_colsel"])
            if n == 3 and st.session_state.get("prob_saved") is not None: f.prob = st.session_state["prob_saved"]      # the weights the SME saved
            if n == 3: st.session_state.setdefault("run_cfg", {})[3] = st.session_state.get("prob_saved")
            if n == 4: f.fz = st.session_state.get("fuzzy_cfg") or {}                       # the SME's name settings
            {2: f.deterministic, 3: f.probabilistic, 4: f.fuzzy}[n]()
            if n == 4:                                                    # the example people are picked from this funnel: no second slow run
                ex_ = tuple(dpf.pick_from_funnel(f)) or tuple(s1.get("yellow", ()))
                s1["yellow"] = ex_
                if st.session_state.get("result"): st.session_state["result"][0]["yellow"] = ex_
        ran = True
    if not ran: st.stop()
    stage, n_in, matched = f.stats[n - 2]
    order = ["Deterministic", "Probabilistic", "Fuzzy"]                # "passed on" is what was left AT THIS STEP, even when later steps have run since
    left = [i for i in f.ids if f.stage_of.get(i) is None or order.index(f.stage_of[i]) > n - 2]
    cl = f.cluster_ids()
    m = st.columns(3)
    m[0].metric("Records in", f"{n_in:,}"); m[1].metric("Matched", f"{matched:,}", f"{pct(matched, n_in)} of {n_in:,}", delta_color="off")
    m[2].metric("Passed on" if n < 4 else "Unmatched", f"{len(left):,}", "go on to the next step" if n < 4 else "no step could match them", delta_color="off")
    if n > 2: st.caption(f"{len(f.review):,} pairs are in the review list so far.")
    if n == 4:                                                          # one box with a copy button: the details of this run
        _fs = getattr(f, "fstats", None) or {}
        _lines = ["Step 4 details", "second fields used: " + (", ".join(c[0] for c in f.custom if len(c) == 1) or "none"),
                  "name columns used: " + (", ".join(refresh.funnel_roles(s1).get("name", [])) or "NONE (Step 4 cannot compare names)"), "settings: " + str(getattr(f, "fz", {}) or "default"), f"group size limit: {f.cap}", f"records in: {n_in:,}  matched: {matched:,}  review pairs: {len(f.review):,}"]
        _lines += [f"{k}: {v:,}" for k, v in _fs.items()] or ["no pair was checked"]
        _why = collections.Counter(r[3].split(" (")[0][:60] for r in f.review[:20000]).most_common(3)
        _lines += [f"review reason: {w} ({c:,})" for w, c in _why]
        st.code("\n".join(_lines), language=None)
    if n == 4 and matched == 0 and not st.session_state.get("fuzzy_colsel") and not st.session_state.get("prob_colw"):
        st.info("Nothing linked because no second field was chosen. A similar name links two records only when something else agrees too. Click Refresh, select columns such as the company or the city under Second fields, and run again. The similar-name pairs without one are in the review list.")
    if n == 3 and st.session_state.get("prob_colw"):                  # the columns and weights the SME set stay visible after the run
        st.caption("Columns and weights used in this run")
        st.dataframe(pd.DataFrame([(c, round(a / 10, 1)) for c, (a, d_) in st.session_state["prob_colw"].items()], columns=["column", "weight (0 to 1)"]), hide_index=True, width="stretch")
    if n == 3 and hasattr(f, "model"):
        mo = f.model; lab = {"email": ["agree", "differ"], "phone": ["agree", "differ"], "name": ["same", "very close", "close", "different"]}
        import math
        colname = lambda fl: " + ".join(f.custom[int(fl[6:])]) if fl.startswith("custom") and fl[6:].isdigit() and int(fl[6:]) < len(f.custom) else fl
        wt = [(colname(fl) + ("" if fl in lab else " (your column)"), lab.get(fl, ["agree", "differ"])[l], round(math.log2(mo["m"][j][l] / mo["u"][j][l]), 1), "your weight" if (fl, l) in mo.get("sme", {}) else "learned from the data")
              for j, fl in enumerate(mo["fields"]) for l in range(len(mo["m"][j]))]
        with st.expander("Weights used in this step (bits: positive = for a match, negative = against)"):
            st.dataframe(pd.DataFrame(wt, columns=["field", "level", "weight", "where it came from"]), hide_index=True, width="stretch")
    cols, rows = f.cols, f.rows
    me = [i for i in f.ids if f.stage_of.get(i) == stage]
    sz_ = f.sizes(); gsz = {}
    for i in me: gsz[f.find(i)] = sz_[i]                              # the size of every group this step formed
    g1, g2 = st.columns(2)                                            # a pie chart and a histogram, like Step 1
    g1.altair_chart(charts.stage_pie(matched, len(left), name, "Passed on" if n < 4 else "Unmatched"), width="stretch")
    g2.altair_chart(charts.dot_chart(matched, len(left), "Matched", "Passed on" if n < 4 else "Unmatched"), width="content")
    summary = [("Step", f"{n}: {stage}"), ("Records in", n_in), ("Matched", matched), ("Passed on" if n < 4 else "Unmatched", len(left)), ("Pairs in review list", len(f.review))]
    fkey = (n, id(f), f.done, len(f.review))
    if st.session_state.get(f"files{n}_for") != fkey:                                    # only the small CSV files for View are written now; the Excel files are built when a Download button is clicked
        ex = demo_rows(n, f, me, cl, s1.get("yellow", ()))                                     # about 5 records to show for this step
        engine.save_view(f"step{n}_matched_{name.lower()}", cols, rows, me, [("group_id", lambda i: cl[i]), ("matched_by", lambda i: f.why.get(i, ""))])
        engine.save_view(f"step{n}_passed_on" if n < 4 else f"step{n}_could_not_match", cols, rows, left)
        got = lambda: dpf.to_xlsx(cols, rows, me, [("group_id", lambda i: cl[i]), ("matched_by", lambda i: f.why.get(i, ""))], summary, f.review if n > 2 else None, [i for i in ex if i in set(me)], engine.YEL)
        still = [i for i in ex if i in set(left)]                                             # example records that are passed on from this step
        rest = lambda: dpf.to_xlsx(cols, rows, left, [("note", lambda i: "goes to the next step" if n < 4 else "no step could match this record")], summary, f.review if n == 4 else None, still, engine.YEL)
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
