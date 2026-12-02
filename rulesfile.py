"""The user picks the columns on the page; the SME writes in plain words what each column is for. Sheets of the rules file:
  columns  : column | rule   (one row per chosen column; the SME types a sentence)
  settings : setting | value | meaning                      (numbers: limits, recent days, freshness days ...)
The sentences are read in two ways: by keywords (no AI) or by AI (optional). Either way the result is shown back before it is used."""
import io, re
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill

ACTIONS = {"Match: same email": "email", "Match: same phone number": "phone", "Match: name (first, last or full name)": "name",
           "Match: same value": "exact", "Match: same value, with a similar name": "namew",
           "Active: date of last interaction": "date", "Active: activity count": "count", "Active: email bounced flag": "bounce",
           "Active: status": "status", "Active: job title": "title", "Active: source date (freshness)": "fresh", "Not used": None}
VALUES_HELP = {"bounce": "values that mean bounced, for example Y", "status": "statuses that mean the person left or cannot be contacted",
               "title": "words that mark a buying or influencing role, for example manager, director"}
SETTINGS = [("ignore_value_shared_by_more_than", 50, "Match: a value shared by more records than this is ignored (shared phone lines, shared mailboxes)"),
            ("ignore_shared_mailboxes", "Y", "Match: Y = ignore info@, sales@ and similar"),
            ("deterministic_names_must_agree", "Y", "Step 2: Y = a shared email or phone links people only if their names do not clash; N = a shared email or phone always links"),
            ("recent_days", 365, "Active: recent means within this many days"), ("min_count", 1, "Active: an activity count from this number counts as engaged"),
            ("freshness_days", 180, "Active: the source must have been updated within this many days")]

PROB = {"email_agree": ("email", 0), "email_differ": ("email", 1), "phone_agree": ("phone", 0), "phone_differ": ("phone", 1),
        "name_same": ("name", 0), "name_very_close": ("name", 1), "name_close": ("name", 2), "name_different": ("name", 3),
        "custom_agree": ("custom", 0), "custom_differ": ("custom", 1)}
PROB_HELP = {"email_agree": "Weight when the emails agree. Bigger = stronger evidence of the same person. About 8 strong, 4 medium, 1 weak (or write the word). Empty = the system learns it",
             "email_differ": "Weight when both records have an email and they differ. Negative = evidence against, for example -4", "phone_agree": "Weight when the phones agree",
             "phone_differ": "Weight when both have a phone and they differ", "name_same": "Weight when the names are the same (rare names are weighted up automatically unless you set this)",
             "name_very_close": "Weight when the names are very close (Jaro-Winkler 0.92 or higher, or initials)", "name_close": "Weight when the names are close (Jaro-Winkler 0.80 to 0.92)",
             "name_different": "Weight when the names are different. Usually a big negative number, for example -8",
             "custom_agree": "Weight when a column used in a 'Match: same value' rule agrees", "custom_differ": "Weight when such a column differs"}

def _style_rule_cells(ws, last=200):
    """Colour the rule cells down to row `last` (yellow = write here). The coloured area also gives the sheet a vertical scroll bar. Returns True when something changed."""
    if ws.cell(last, 2).fill.fill_type == "solid": return False
    y = PatternFill("solid", start_color="FFFFF2CC")
    for row in range(2, last + 1): ws.cell(row, 2).fill = y
    return True

def _add_row(ws, column):
    """Put a column name in the first empty row of the sheet (the coloured rule cells below the data must not push it down)."""
    row = 2
    while ws.cell(row, 1).value not in (None, ""): row += 1
    ws.cell(row, 1).value = column
    return row

def template(cols, rows, chosen):
    wb = Workbook(); ws = wb.active; ws.title = "columns"; ws.append(["column", "rule"])
    for c in chosen: ws.append([c, None])
    for cell in ws[1]: cell.font = Font(bold=True)
    for c in range(2, len(chosen) + 2): ws.cell(c, 2).fill = PatternFill("solid", start_color="FFFFF2CC")      # the cells the SME writes in
    for col, w in zip("AB", (30, 90)): ws.column_dimensions[col].width = w
    _style_rule_cells(ws); ws.freeze_panes = "A2"; wb.views[0].showVerticalScroll = True; wb.views[0].showHorizontalScroll = True      # the header stays on top; the sheet scrolls
    s = wb.create_sheet("settings"); s.append(["setting", "value", "meaning"])
    for x in SETTINGS: s.append(list(x))
    s.column_dimensions["A"].width = 34; s.column_dimensions["B"].width = 12; s.column_dimensions["C"].width = 100
    p = wb.create_sheet("probabilistic"); p.append(["setting", "value", "meaning"])
    for x in prob_rows(): p.append(list(x))
    p.column_dimensions["A"].width = 22; p.column_dimensions["B"].width = 12; p.column_dimensions["C"].width = 130
    h = wb.create_sheet("how_to_use")
    lines = ["1. In the 'columns' sheet, write in the yellow cells, in your own words, what to do with each column.",
             "2. Say whether it is for MATCHING (when are two records the same person?) or for the ACTIVE state (is the person still active?), and write the values you mean.",
             "3. To match on two columns together, add 'group A' to both sentences (any letter).",
             "4. Step 3 (probabilistic): in the 'probabilistic' sheet write a weight for each kind of evidence, or leave it empty to let the system learn it. Positive = for a match, negative = against.",
             "5. Change the numbers in the 'settings' sheet if needed."]
    for line in lines: h.append([line])
    h.column_dimensions["A"].width = 150
    buf = io.BytesIO(); wb.save(buf); return buf.getvalue()

def _rows(wb, name):
    return [r for r in wb[name].iter_rows(min_row=2, values_only=True) if any(v not in (None, "") for v in r)] if name in wb.sheetnames else []
def _split(text): return [x.strip() for x in str(text or "").split(",") if x.strip()]

def read_file(data, cols):
    """-> (items [{column, instruction}], settings rows dict, errors)"""
    wb = load_workbook(io.BytesIO(data), data_only=True); errors = []; low = {c.lower(): c for c in cols}; items = []
    hdr = [str(h or "").strip().lower() for h in next(wb["columns"].iter_rows(min_row=1, max_row=1, values_only=True), [])] if "columns" in wb.sheetnames else []
    ti = hdr.index("rule") if "rule" in hdr else hdr.index("what_should_we_do") if "what_should_we_do" in hdr else 1
    for r in _rows(wb, "columns"):
        c0, text = (r[0] if r else None), (r[ti] if len(r) > ti else None)
        if not text or not str(text).strip(): continue
        col = low.get(str(c0 or "").strip().lower())
        if not col: errors.append(f"columns: '{c0}' is not a column in the data file"); continue
        items.append(dict(column=col, instruction=str(text).strip()))
    return items, {str(k).strip(): v for k, v, *_ in _rows(wb, "settings") + _rows(wb, "probabilistic")}, errors

KEY = re.compile(r"(?:\b(?:words?|roles?|such as|like|values?|when|if|is|are|equals?)\b|[:=])\s*(.*)$", re.I)
def _values(text):
    tail, m = "", KEY.search(text)
    while m: tail = m.group(1); m = KEY.search(tail)            # keep what follows the LAST keyword: "when the value is Y" -> "Y"
    return [v.strip(" .\"'") for v in re.split(r",|;|/|\bor\b|\band\b", tail) if v.strip(" .\"'") and len(v.strip()) <= 40][:10]

def interpret_keywords(items):
    """No AI: read each sentence with simple keywords. Returns [{column, instruction, action, group, values, how}]."""
    out = []
    for it in items:
        t = it["instruction"].lower(); act = None
        if re.search(r"not used|ignore|skip|do not use|don.t use|nothing", t): act = "Not used"
        elif "bounce" in t: act = "Active: email bounced flag"
        elif re.search(r"\bstatus\b|\bleft\b|resigned", t): act = "Active: status"
        elif re.search(r"title|buying role|\brole", t): act = "Active: job title"
        elif re.search(r"fresh|source date|loaded|data date|last updated by the source", t): act = "Active: source date (freshness)"
        elif re.search(r"activity count|number of (activities|interactions|logins)|logins|how many", t): act = "Active: activity count"
        elif re.search(r"last (activity|interaction|contact|modified|touch)|recent|date of last|activity date|engage", t): act = "Active: date of last interaction"
        elif re.search(r"similar name|close name|with (a )?name|and the name|name also", t): act = "Match: same value, with a similar name"
        elif re.search(r"phone|mobile|telephone", t): act = "Match: same phone number"
        elif re.search(r"e-?mail", t): act = "Match: same email"
        elif re.search(r"first name|last name|full name|surname|\bname\b", t): act = "Match: name (first, last or full name)"
        elif re.search(r"same|equal|match|exact|identical|duplicate|unique", t): act = "Match: same value"
        g = re.search(r"group\s+([a-z0-9])\b", t)
        both = re.search(r"together|\bboth\b|all of (these|them)|all (these|of them) |along with|as well as|and also|must all|at the same time|\band\b.*\bsame\b", t) if not g else None
        out.append(dict(it, action=act, group=g.group(1).upper() if g else ("AND" if both and act and act.startswith("Match") else None),
                        values=_values(it["instruction"]) if act in ("Active: email bounced flag", "Active: status", "Active: job title") else [], how="keywords"))
    return out

COMBINE = ["Any one of the rules (OR)", "All the rules together (AND)"]
def det_combine(dr, combine):
    """Step 2 rules {email, phone, exact} -> with 'All the rules together' every rule's column must agree at once (one group)."""
    if not dr or combine != COMBINE[1]: return dr
    cs = list(dr["email"]) + list(dr["phone"]) + [c for g in dr["exact"] for c in g]
    return dict(email=[], phone=[], exact=[tuple(dict.fromkeys(cs))]) if cs else dr

def build(interp, settings_rows, cols, errors=None, combine=None):
    """interp: [{column, action, group, values, instruction}] -> dict(roles, custom, namew, settings, active, errors)"""
    errors = list(errors or [])
    roles, namew, groups, act = {"email": [], "phone": [], "name": []}, [], {}, {}
    for it in interp:
        col, what = it["column"], it.get("action")
        if what is None: errors.append(f"{col}: could not tell what to do from \"{it['instruction']}\". Please write it more clearly."); continue
        kind = ACTIONS.get(what)
        if it.get("group") and what.startswith("Match") and kind in ("email", "phone", "name"): groups.setdefault(it["group"], []).append((col, it["instruction"]))    # "group A" or words like "together": all these columns must agree (AND)
        elif kind in ("email", "phone", "name"): roles[kind].append(col)
        elif kind == "exact": groups.setdefault(it.get("group") or "~" + col, []).append((col, it["instruction"]))
        elif kind == "namew": namew.append((col, it["instruction"]))
        elif kind:
            if kind in act: errors.append(f"{col}: more than one column chosen for '{what}'; the last one is used")
            act[kind] = (col, [v for v in it.get("values", []) if v])
    if combine == COMBINE[1]:                                       # the SME chose AND: every matching column must agree at once
        allc = [(c, "All the rules together") for k in ("email", "phone", "name") for c in roles[k]] + [x for g in groups.values() for x in g]
        if allc: roles = {"email": [], "phone": [], "name": []}; groups = {"ALL": list(dict(((c, t), 1) for c, t in allc))}
    custom = [(tuple(c for c, _ in g), g[0][1], True) for g in groups.values()]
    if namew and not roles["name"]: errors.append("'same value, with a similar name' needs a column used as the person's name"); namew = []
    def num(k, d):
        try: return int(float(settings_rows.get(k, d)))
        except (TypeError, ValueError): errors.append(f"settings: {k} must be a number"); return d
    prob, perr = prob_from_rows(settings_rows); errors += ["probabilistic: " + e for e in perr]
    det = dict(names_agree=str(settings_rows.get("deterministic_names_must_agree", "Y")).strip().upper() != "N")
    settings = dict(cap=max(num("ignore_value_shared_by_more_than", 50), 2), generic=str(settings_rows.get("ignore_shared_mailboxes", "Y")).strip().upper() != "N")
    active = None
    if act:
        g = lambda k: act.get(k, (None, []))
        active = dict(date_col=g("date")[0], days=num("recent_days", 365), count_col=g("count")[0], min_count=num("min_count", 1),
                      bounce_col=g("bounce")[0], bounce_vals=set(g("bounce")[1]), gone_col=g("status")[0], gone_vals=set(g("status")[1]),
                      title_col=g("title")[0], title_words=[w.lower() for w in g("title")[1]], fresh_col=g("fresh")[0], sla_days=num("freshness_days", 180))
        if not (active["date_col"] or active["count_col"]): errors.append("Active: no column says the date of the last interaction or an activity count")
    return dict(roles=roles, custom=custom, namew=namew, settings=settings, active=active, prob=prob, det=det, errors=errors)


def setting_rows():
    """Step 1 numbers as rows for the online table: (setting, value as text, meaning)."""
    return [(k, str(v), m) for k, v, m in SETTINGS]

def prob_rows():
    """Step 3 thresholds and weights as rows for the online table on the Probabilistic page."""
    return [("merge_probability", "0.85", "Link two records when their match probability is at or above this (0 to 1)"),
            ("review_probability", "0.03", "From this up to the merge probability, the pair goes to the steward review list")] + [(k, "", PROB_HELP[k]) for k in PROB]

def fuzzy_rows():
    """Step 4 settings the SME can change: [(setting, default, meaning)]."""
    return [("fuzzy_name_similarity", "0.85", "Names count as similar when the TF-IDF similarity is at or above this (0 to 1). Lower = more matches and more mistakes"),
            ("fuzzy_second_field_required", "Y", "Y = two similar names link only if a second field (email, phone, company domain) also agrees. N = a similar name alone links (risky)")]
def fuzzy_sheet_rows():
    """The Step 4 settings for the page: from the workbook's 'probabilistic' sheet when it has them, else the defaults."""
    base = {k: v for k, v, _ in fuzzy_rows()}; f = sync_file()
    if f is not None and f.exists():
        wb = load_workbook(f, data_only=True)
        if "probabilistic" in wb.sheetnames:
            for r in wb["probabilistic"].iter_rows(min_row=2, values_only=True):
                if r and r[0] in base and r[1] not in (None, ""): base[r[0]] = str(r[1])
    return [(k, base[k], m) for k, _, m in fuzzy_rows()]
def fuzzy_from_rows(vals):
    """{setting: text} -> (dict for the Funnel, errors)"""
    cfg, err = {}, []
    try: cfg["tfidf"] = min(max(float(vals.get("fuzzy_name_similarity", .85)), 0.0), 1.0)
    except (TypeError, ValueError): err.append("fuzzy_name_similarity must be a number between 0 and 1")
    cfg["second"] = str(vals.get("fuzzy_second_field_required", "Y")).strip().upper() != "N"
    return cfg, err

def prob_from_rows(rows):
    """rows: {setting: text} -> (prob dict for Funnel, errors)"""
    errors, weights, prob = [], {}, {}
    for k, (kind, lvl) in PROB.items():
        v = rows.get(k)
        if v in (None, ""): continue
        word = {"strong": 8, "medium": 4, "weak": 1}.get(str(v).strip().lower())
        try: weights[(kind, lvl)] = (word if lvl == 0 else -word) if word is not None else float(v)
        except (TypeError, ValueError): errors.append(f"{k} must be a number or strong, medium, weak")
        if word is not None and lvl not in (0, 1): errors.append(f"{k}: use a number here")
    if weights: prob["weights"] = weights
    for key, name in (("merge_probability", "merge_p"), ("review_probability", "review_p")):
        v = rows.get(key)
        if v not in (None, ""):
            try: prob[name] = min(max(float(v), 0.0), 1.0)
            except (TypeError, ValueError): errors.append(f"{key} must be a number between 0 and 1")
    return prob, errors


def fetch_online(url):
    """Download the rules workbook from a share link (Excel Online / OneDrive / SharePoint / Google Sheets). The link must allow viewing without signing in."""
    import re, urllib.request
    u = url.strip()
    m = re.match(r"https://docs\.google\.com/spreadsheets/d/([\w-]+)", u)
    if m: u = f"https://docs.google.com/spreadsheets/d/{m.group(1)}/export?format=xlsx"
    elif re.search(r"(sharepoint\.com|1drv\.ms|onedrive\.live\.com)", u) and "download=1" not in u: u += ("&" if "?" in u else "?") + "download=1"
    try:
        data = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "rules-loader/1.0"}), timeout=60).read()
    except Exception as e:
        raise RuntimeError(f"Could not open the link ({e}). Share the workbook so that anyone with the link can view it.")
    if data[:2] != b"PK": raise RuntimeError("The link did not give an Excel file. It may need a sign-in. Share it so that anyone with the link can view it.")
    return data


import os
def _link_file():
    import engine
    return os.path.join(engine.OUT, "rules_link.txt")                # system temp folder, not the project
def save_link(url):
    try:
        os.makedirs(os.path.dirname(_link_file()), exist_ok=True); open(_link_file(), "w", encoding="utf-8").write(url.strip())
    except OSError: pass
def saved_link():
    try: return open(_link_file(), encoding="utf-8").read().strip()
    except OSError: return ""


import glob, pathlib
SYNC_NAME = "Contact Matching Rules"
def sync_dir():
    """The folder that holds the rules workbook: a cloud folder that is synced on this computer (OneDrive or Google Drive), else the Documents folder, so the app also works on a computer with no cloud folder (a Windows laptop, for example).
    The environment variable RULES_DIR picks the folder yourself."""
    env = os.environ.get("RULES_DIR")
    if env and os.path.isdir(os.path.expanduser(env)): return pathlib.Path(os.path.expanduser(env))
    pats = ["~/Library/CloudStorage/OneDrive*", "~/OneDrive*", "~/Library/CloudStorage/GoogleDrive-*/My Drive", "~/Google Drive*/My Drive", "~/Google Drive"]
    pats += [f"{d}:/My Drive" for d in "GHDEFIJK"]                                   # Google Drive for desktop on Windows is a drive letter
    for pat in pats:
        for p in sorted(glob.glob(os.path.expanduser(pat))):
            if os.path.isdir(p): return pathlib.Path(p)
    docs = pathlib.Path.home() / "Documents"
    return docs if docs.is_dir() else pathlib.Path.home()
def sync_file():
    d = sync_dir(); return d / SYNC_NAME / "matching_rules.xlsx" if d else None
def create_in_sync(cols, rows, chosen):
    """Write the workbook with the chosen columns into the synced cloud folder. An existing workbook is never overwritten (it holds the SME's work). Returns (path, created)."""
    f = sync_file()
    if f is None: return None, False
    if f.exists(): return f, False
    f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(template(cols, rows, chosen)); return f, True
def read_sync():
    f = sync_file(); return f.read_bytes() if f and f.exists() else None


def update_in_sync(cols, rows, chosen):
    """Keep the workbook in the cloud folder in step with the selected columns: create it, or add the columns that are missing. The SME's text is never changed.
    Returns (path, number of columns added)."""
    f = sync_file()
    if f is None: return None, 0
    if not f.exists():
        if chosen: create_in_sync(cols, rows, chosen)
        return f, len(chosen)
    wb = load_workbook(f); ws = wb["columns"] if "columns" in wb.sheetnames else wb.active; changed = False
    if str(ws.cell(1, 2).value or "").strip().lower() == "example_values": ws.delete_cols(2); changed = True       # older sheets had a column of sample values
    if str(ws.cell(1, 2).value or "").strip().lower() == "what_should_we_do": ws.cell(1, 2).value = "rule"; changed = True
    have = {str(r[0].value).strip().lower() for r in ws.iter_rows(min_row=2) if r[0].value}
    add = [c for c in chosen if c.lower() not in have]
    for c in add:
        _add_row(ws, c)
    if "settings" in wb.sheetnames:                                           # a setting added later (for example the Step 2 one) appears in older sheets too
        have_s = {str(x[0].value).strip() for x in wb["settings"].iter_rows(min_row=2) if x[0].value}
        for k, v, m in SETTINGS:
            if k not in have_s: wb["settings"].append([k, v, m]); changed = True
    if ws.freeze_panes != "A2": ws.freeze_panes = "A2"; changed = True
    if _style_rule_cells(ws): changed = True
    if add or changed: wb.save(f)
    return f, len(add)

def sheet_preview(chosen=None):
    """The 'columns' sheet for showing in the page: [(column, rule)], only the selected columns when chosen is given."""
    f = sync_file()
    if f is None or not f.exists(): return []
    wb = load_workbook(f, data_only=True); ws = wb["columns"] if "columns" in wb.sheetnames else wb.active
    keep = None if chosen is None else {c.lower() for c in chosen}
    return [(str(r[0] or ""), str(r[1] or "")) for r in ws.iter_rows(min_row=2, values_only=True) if r and r[0] and (keep is None or str(r[0]).strip().lower() in keep)]


def write_rules(changes):
    """Write rules typed in the app into the Excel sheet: {column name: rule text}. Only the rule cells of those columns change. Returns how many were written."""
    f = sync_file()
    if f is None or not f.exists() or not changes: return 0
    wb = load_workbook(f); ws = wb["columns"] if "columns" in wb.sheetnames else wb.active; n = 0
    low = {k.lower(): v for k, v in changes.items()}
    for row in ws.iter_rows(min_row=2):
        k = str(row[0].value or "").strip().lower()
        if k in low: row[1].value = low[k] or None; n += 1
    if n: wb.save(f)
    return n

def remove_columns(names):
    """Delete these columns' rows from the sheet, whether or not a rule is written. Returns how many rows were removed."""
    f = sync_file()
    if f is None or not f.exists() or not names: return 0
    wb = load_workbook(f); ws = wb["columns"] if "columns" in wb.sheetnames else wb.active; drop = {n.lower() for n in names}; n = 0
    for row in reversed(list(ws.iter_rows(min_row=2))):
        if row[0].value and str(row[0].value).strip().lower() in drop: ws.delete_rows(row[0].row); n += 1
    if n: wb.save(f)
    return n

def write_setting(key, value):
    """Save one setting in the SME's workbook (the 'settings' sheet). Returns True when written."""
    f = sync_file()
    if f is None or not f.exists(): return False
    wb = load_workbook(f)
    if "settings" not in wb.sheetnames: return False
    ws = wb["settings"]
    for row in ws.iter_rows(min_row=2):
        if str(row[0].value or "").strip() == key: row[1].value = value; wb.save(f); return True
    ws.append([key, value]); wb.save(f); return True


# ---------- Step 2: the SME's own sheet of exact-match rules ('deterministic' sheet in the same workbook) ----------
DET_SHEET = "deterministic"
PROB_COLS_SHEET, FUZZY_COLS_SHEET, ACTIVE_SHEET = "probabilistic_columns", "fuzzy_columns", "active_state"
def _det_ws(wb, create=False, sheet=None):
    sheet = sheet or DET_SHEET
    if sheet in wb.sheetnames: return wb[sheet]
    if not create: return None
    ws = wb.create_sheet(sheet, 1); ws.append(["column", "rule"])
    for cell in ws[1]: cell.font = Font(bold=True)
    ws.column_dimensions["A"].width = 30; ws.column_dimensions["B"].width = 90; ws.freeze_panes = "A2"; _style_rule_cells(ws)
    return ws
def det_sync(cols, rows, chosen, sheet=None):
    """Put the selected columns in the 'deterministic' sheet (creating the workbook and the sheet when needed). The SME's text is never changed. Returns how many were added."""
    f = sync_file()
    if f is None: return 0
    if not f.exists(): create_in_sync(cols, rows, [])
    wb = load_workbook(f); ws = _det_ws(wb, True, sheet); have = {str(r[0].value).strip().lower() for r in ws.iter_rows(min_row=2) if r[0].value}
    add = [c for c in chosen if c.lower() not in have]
    for c in add: _add_row(ws, c)
    styled = _style_rule_cells(ws)
    if add or styled or (sheet or DET_SHEET) not in load_workbook(f).sheetnames: wb.save(f)
    return len(add)
def det_preview(chosen, sheet=None):
    f = sync_file()
    if f is None or not f.exists(): return []
    ws = _det_ws(load_workbook(f, data_only=True), False, sheet)
    if ws is None: return []
    keep = {c.lower() for c in chosen}
    return [(str(r[0] or ""), str(r[1] or "")) for r in ws.iter_rows(min_row=2, values_only=True) if r and r[0] and str(r[0]).strip().lower() in keep]
def det_write(changes, drop=(), sheet=None):
    """changes: {column: rule text}; drop: columns whose rows are deleted."""
    f = sync_file()
    if f is None or not f.exists(): return
    wb = load_workbook(f); ws = _det_ws(wb, False, sheet)
    if ws is None: return
    low = {k.lower(): v for k, v in changes.items()}; gone = {d.lower() for d in drop}
    for row in reversed(list(ws.iter_rows(min_row=2))):
        k = str(row[0].value or "").strip().lower()
        if k in gone: ws.delete_rows(row[0].row)
        elif k in low: row[1].value = low[k] or None
    wb.save(f)
def det_rules(chosen):
    """Read the SME's sentences for the selected columns and turn them into exact-match rules: (rules dict or None, warnings)."""
    items = [dict(column=c, instruction=t) for c, t in det_preview(chosen) if t.strip()]
    if not items: return None, []
    warn, email, phone, groups = [], [], [], {}
    for it in interpret_keywords(items):
        a = it.get("action")
        if it.get("group") and a and a.startswith("Match"): groups.setdefault(it["group"], []).append(it["column"])       # "group A" or words like "together": all these columns must agree
        elif a == "Match: same email": email.append(it["column"])
        elif a == "Match: same phone number": phone.append(it["column"])
        elif a == "Match: same value": groups.setdefault(it.get("group") or "~" + it["column"], []).append(it["column"])
        else: warn.append(f"Could not read the rule for '{it['column']}' as an exact match: \"{it['instruction']}\". Write for example: match when it is the same.")
    exact = [tuple(v) for v in groups.values()]
    return (dict(email=email, phone=phone, exact=exact) if (email or phone or exact) else None), warn


# ---------- Step 3: the SME's weights, in the 'probabilistic' sheet of the same workbook ----------
def prob_sheet_rows():
    """The weights and thresholds for the page: [(setting, value text, meaning)]. Taken from the workbook when it has the sheet, else the defaults."""
    base = {k: (v, m) for k, v, m in prob_rows()}; order = [k for k, _, _ in prob_rows()]
    f = sync_file()
    if f is not None and f.exists():
        wb = load_workbook(f, data_only=True)
        if "probabilistic" in wb.sheetnames:
            for r in wb["probabilistic"].iter_rows(min_row=2, values_only=True):
                if r and r[0] in base: base[r[0]] = ("" if r[1] is None else str(r[1]), base[r[0]][1])
    return [(k, base[k][0], base[k][1]) for k in order]
def prob_sheet_write(values):
    """values: {setting: text}. Saves them in the workbook's 'probabilistic' sheet (created when missing)."""
    f = sync_file()
    if f is None or not f.exists(): return False
    wb = load_workbook(f)
    if "probabilistic" not in wb.sheetnames:
        p = wb.create_sheet("probabilistic"); p.append(["setting", "value", "meaning"])
        for x in prob_rows(): p.append(list(x))
    ws = wb["probabilistic"]; seen = set()
    for row in ws.iter_rows(min_row=2):
        k = row[0].value
        if k in values: row[1].value = (values[k] or None); seen.add(k)
    meaning = {k: m for k, _, m in prob_rows()}
    for k, v in values.items():
        if k not in seen: ws.append([k, v or None, meaning.get(k, "")])
    wb.save(f); return True

def online_url():
    """A link that opens the cloud folder's rules sheet in the browser (new tab). Google Drive: a search for the file, so it is one click to open it in Google Sheets."""
    f = sync_file()
    if f is None: return None
    if "GoogleDrive" in str(f): return "https://drive.google.com/drive/search?q=" + SYNC_NAME.replace(" ", "%20") + "%20matching_rules"
    return "https://www.office.com/launch/excel"



# ---------- Steps 3 and 4: columns the SME adds, with a sentence next to each (same way as Step 1) ----------
def parse_weight(text):
    """'strong' / 'weak' / '6' / '6 when the same, -3 when different' -> (weight when they agree, weight when they differ) or None."""
    t = text.lower(); words = {"strong": 8, "medium": 4, "weak": 1}
    nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", t)]
    w = next((v for k, v in words.items() if k in t), None)
    if len(nums) >= 2: return (round(nums[0] * 10, 1), round(nums[1] * 10, 1)) if max(abs(nums[0]), abs(nums[1])) <= 1 else (nums[0], nums[1])      # two numbers from 0 to 1 are strengths too
    if nums and 0 <= nums[0] <= 1: return round(nums[0] * 10, 1), round(-nums[0] * 5, 1) + 0.0                 # a strength from 0 to 1: +1 is the strongest (10 bits), and half as much against when they differ
    if nums: return nums[0], round(-nums[0] / 2, 1)
    if w is not None: return float(w), round(-w / 2, 1)
    return None
def prob_col_weights(chosen):
    """{column: (agree weight, differ weight)}, warnings - read from the 'probabilistic_columns' sheet."""
    out, warn = {}, []
    for c, t in det_preview(chosen, PROB_COLS_SHEET):
        if not t.strip(): continue
        w = parse_weight(t)
        if w is None: warn.append(f"Could not read the weight for '{c}': \"{t}\". Write a number from 0 to 1 (for example +0.8), or strong, medium, weak.")
        else: out[c] = w
    return out, warn
def fuzzy_columns(chosen):
    """Columns that count as a second field when they agree, from the 'fuzzy_columns' sheet (a row that says 'not used' is left out)."""
    return [c for c, t in det_preview(chosen, FUZZY_COLS_SHEET) if not re.search(r"not used|ignore|skip|do not|don.t", t.lower())]       # an empty box counts: a selected column is a second field unless the SME writes 'not used'
