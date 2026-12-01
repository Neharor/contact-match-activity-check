"""View button: shows the records of one result in a pop-up on the same page (no new tab), with a scroll bar, a search box and downloads."""
import io, os
import pandas as pd
import streamlit as st
import engine

SHOW = 1000                                                    # a pop-up with tens of thousands of rows would be slow

@st.dialog("Records", width="large")
def _show(name):
    path = os.path.join(engine.VIEW_DIR, name + ".csv")
    if not os.path.exists(path): st.info("Nothing to show yet."); return
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    q = st.text_input("Search in these records", placeholder="Type a name, email or phone", key="vq_" + name)
    if q: df = df[df.apply(lambda r: r.astype(str).str.contains(q, case=False, regex=False).any(), axis=1)]
    st.caption(f"{len(df):,} records" + (f". Showing the first {SHOW:,}; search to find others." if len(df) > SHOW else ". Scroll down to see more."))
    st.dataframe(df.head(SHOW), width="stretch", height=420)
    st.download_button("Download these records as CSV", df.to_csv(index=False).encode("utf-8-sig"), name + ".csv", "text/csv", width="stretch", key="vc_" + name)
    st.caption("The full Excel file is in the Download section of the page.")

def view_button(label, name, container=None):
    if (container or st).button(label, key="view_" + name, width="stretch"): _show(name)
