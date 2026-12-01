"""View page: shows the records of one result in its own browser tab. Opened by the View buttons."""
import os
import pandas as pd
import streamlit as st
import engine

st.header("View records")
files = sorted(f[:-4] for f in os.listdir(engine.VIEW_DIR) if f.endswith(".csv")) if os.path.isdir(engine.VIEW_DIR) else []
if not files: st.info("Nothing to view yet. Run a step first."); st.stop()
want = st.query_params.get("file"); pick = st.selectbox("Result", files, index=files.index(want) if want in files else 0, format_func=lambda s: s.replace("_", " "))
df = pd.read_csv(os.path.join(engine.VIEW_DIR, pick + ".csv"), dtype=str, keep_default_na=False)
q = st.text_input("Search in these records", placeholder="Type a name, email or phone")
if q: df = df[df.apply(lambda r: r.astype(str).str.contains(q, case=False, regex=False).any(), axis=1)]
st.caption(f"{len(df):,} records")
st.dataframe(df, width="stretch", height=600)
import io
d1, d2 = st.columns(2)
d1.download_button("Download as CSV", df.to_csv(index=False).encode("utf-8-sig"), pick + ".csv", "text/csv", width="stretch")
buf = io.BytesIO(); df.to_excel(buf, index=False, sheet_name="records")
d2.download_button("Download as Excel", buf.getvalue(), pick + ".xlsx", width="stretch")
st.caption("The downloads contain the records shown above, including any search you typed.")
