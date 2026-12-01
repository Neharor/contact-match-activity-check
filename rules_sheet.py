"""Rules sheet: the SME's sheet in its own page (opened in a new tab from Step 1). Edit the rules, delete a row with the bin icon, click Save."""
import pandas as pd
import streamlit as st
import rulesfile, sheet_ui

st.header("Rules sheet")
sf = rulesfile.sync_file()
if sf is None or not sf.exists(): st.info("The rules sheet does not exist yet. On Step 1, select the columns first."); st.stop()
st.caption("The SME writes each rule next to its column, in plain words. To delete a column, tick the box at the left of its row and click the bin icon. Then click Save.")
tab = st.radio("Sheet", ["Step 1: matching and active rules", "Step 2: exact-match rules"], horizontal=True, label_visibility="collapsed")
step2 = tab.startswith("Step 2")
if step2:
    import openpyxl
    wb = openpyxl.load_workbook(sf, data_only=True); ws = wb[rulesfile.DET_SHEET] if rulesfile.DET_SHEET in wb.sheetnames else None
    prev = [(str(r[0] or ""), str(r[1] or "")) for r in ws.iter_rows(min_row=2, values_only=True) if r and r[0]] if ws else []
else:
    prev = rulesfile.sheet_preview()
if not prev: st.info("This sheet has no rows yet."); st.stop()
def del_row(c):
    if step2: rulesfile.det_write({}, [c])
    else: rulesfile.remove_columns([c])
collect = sheet_ui.rules_box(f"rp{step2}", prev, del_row, height=420)
def save():
    ch = collect()
    if step2: rulesfile.det_write(ch, [])
    else: rulesfile.write_rules(ch)
    st.session_state["saved_note"] = True
with st.expander("What can the SME write?"):
    st.markdown("Matching: *Match when the email is the same* / *Match when the phone is the same* / *Use as the person's name*.  \nActive state: *Date of the last interaction* / *Person left when status is Inactive or Do Not Contact* / *Bounced when the value is Y* / *Buying roles: manager, director*.  \nNot needed: *Not used*.")
st.button("Save", type="primary", on_click=save, width="stretch")
if st.session_state.pop("saved_note", False): st.success("Saved. Go back to the app tab and click Save the rules (or Load) to use them.")
