"""Contact Match & Activity Check.   Run:  streamlit run app.py
Steps: 1 Lossless Candidate Pruning -> 2 Deterministic -> 3 Probabilistic -> 4 Fuzzy -> 5 Steward Review -> 6 Active State. Each step passes its leftover records on."""
import importlib, os, sys
import streamlit as st

_HERE = os.path.dirname(os.path.abspath(__file__))
for _m in sorted(m for m in list(sys.modules) if getattr(sys.modules[m], "__file__", None)):    # every helper file that lives in this folder
    _mod = sys.modules[_m]; _f = _mod.__file__
    if not _f.endswith(".py") or os.path.dirname(os.path.abspath(_f)) != _HERE: continue
    if os.path.getmtime(_f) > getattr(_mod, "_loaded_at", 0):
        try: _mod = importlib.reload(_mod)
        except Exception: pass                                                       # a half-saved file: try again on the next run
    _mod._loaded_at = __import__("time").time()

st.set_page_config(page_title="Contact Match & Activity Check", layout="centered")
st.markdown("""<style>
/* scroll bars that always show (a Mac hides them otherwise) */
* { scrollbar-width: auto; scrollbar-color: rgba(128,128,128,0.65) rgba(128,128,128,0.18); }
*::-webkit-scrollbar { width: 12px; height: 12px; }
*::-webkit-scrollbar-track { background: rgba(128,128,128,0.18); border-radius: 6px; }
*::-webkit-scrollbar-thumb { background: rgba(128,128,128,0.65); border-radius: 6px; border: 2px solid transparent; background-clip: padding-box; }
[data-testid="stVerticalBlockBorderWrapper"] { overflow-y: scroll !important; }
</style>""", unsafe_allow_html=True)
st.title("Contact Match & Activity Check")
pg = st.navigation([st.Page("step1_lossless/step1_lossless.py", title="Step 1: Lossless Candidate Pruning", default=True),
                    st.Page("step2_deterministic/step2_deterministic.py", title="Step 2: Deterministic"),
                    st.Page("step3_probabilistic/step3_probabilistic.py", title="Step 3: Probabilistic"),
                    st.Page("step4_fuzzy/step4_fuzzy.py", title="Step 4: Fuzzy"),
                    st.Page("step5_review/step5_review.py", title="Step 5: Steward Review"),
                    st.Page("step6_active/step6_active.py", title="Step 6: Active State"),
                    st.Page("rules_sheet.py", title="Rules sheet", url_path="rules")])
pg.run()
