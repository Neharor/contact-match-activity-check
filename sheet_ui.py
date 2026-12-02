"""The rules sheet as a scrolling box of rows (column name, a box to write the rule, a bin to delete). A real scrolling box, so its scroll bar is always visible."""
import streamlit as st

def rules_box(prefix, rows, on_delete, height=175, disabled=False):
    """rows: [(column, rule)]. Draws the box. Returns a function collect() -> {column: text typed} for the rows whose text was changed."""
    with st.container(height=height):
        h1, h2, h3 = st.columns([3, 8, 1]); h1.caption("column"); h2.caption("rule (click a box and write)")
        for col, rule in rows:
            c1, c2, c3 = st.columns([3, 8, 1], vertical_alignment="center")
            c1.markdown(f"**{col}**")
            c2.text_input(col, value=rule, key=f"{prefix}_r_{col}", label_visibility="collapsed", disabled=disabled)
            c3.button("🗑️", key=f"{prefix}_d_{col}", on_click=on_delete, args=(col,), help="Delete this column from the sheet", disabled=disabled)
    def collect():
        out = {}
        for col, rule in rows:
            v = st.session_state.get(f"{prefix}_r_{col}")
            if v is not None and v.strip() != (rule or "").strip(): out[col] = v.strip()
        return out
    return collect
