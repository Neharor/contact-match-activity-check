"""Lossless candidate pruning engine (no UI). Used by app.py.
A record is REMOVED only if no approved rule can match it with any other record."""
import collections, csv, io, random, re, unicodedata
from openpyxl import Workbook, load_workbook
from openpyxl.styles import PatternFill

GENERIC = {"info","sales","support","admin","contact","hello","office","marketing","noreply","no-reply","team","billing","hr","accounts"}
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$")
NOT_PHONE = re.compile(r"(date|created|modified|updated|_id$|^id$|_no$|seats|score|postal|zip|ref|count)", re.I)
FIRST = re.compile(r"(^first|(^|_)fname|given)", re.I); LAST = re.compile(r"(^last|(^|_)lname|surname|family)", re.I)
FULL = re.compile(r"(name|(^|[\s_])nm($|[\s_]))", re.I); NOT_PERSON = re.compile(r"(company|account|org|vendor|legal|bill|business|campaign)", re.I)

# the only rule types we can prune safely: each has a tested necessary condition
RULES = {"email": ("Same email", "email"), "phone": ("Same phone number", "phone"), "name1": ("Name within 1 character edit", "name")}

def _cell(v):                                   # numbers stored as numbers in Excel: 2538886881.0 -> "2538886881"
    if v is None: return ""
    if isinstance(v, float) and v.is_integer(): return str(int(v))
    return str(v)
def _unique(names):                             # blank or repeated headers would overwrite each other
    seen, out = {}, []
    for i, n in enumerate(names):
        n = (str(n).strip() if n is not None else "") or f"column_{i+1}"
        seen[n] = seen.get(n, 0) + 1; out.append(n if seen[n] == 1 else f"{n}_{seen[n]}")
    return out
def load_table(data, filename):
    if filename.lower().endswith(".xlsx"):
        it = load_workbook(io.BytesIO(data), read_only=True, data_only=True).worksheets[0].iter_rows(values_only=True)
        cols = _unique(next(it))
        rows = [{c: _cell(v) for c, v in zip(cols, r)} for r in it if any(v not in (None, "") for v in r)]
    else:
        rd = csv.reader(io.StringIO(data.decode("utf-8-sig"))); cols = _unique(next(rd))
        rows = [dict(zip(cols, r + [""] * (len(cols) - len(r)))) for r in rd if any(x.strip() for x in r)]
    return cols, rows

def shape(v):                                   # masked sample: letters -> a/A, digits -> 9 (no real values leave the machine)
    return re.sub(r"\d", "9", re.sub(r"[a-z]", "a", re.sub(r"[A-Z]", "A", v)))[:40]

def profile(cols, rows):
    out = []
    for c in cols:
        v = [r[c].strip() for r in rows if r[c].strip()]
        out.append({"column": c, "filled %": round(100 * len(v) / max(len(rows), 1)), "distinct": len(set(v)),
                    "shape of 3 values": " | ".join(shape(x) for x in v[:3])})
    return out

def _sample(rows, c): return [r[c].strip() for r in rows[:2000] if r[c].strip()]
def _is_email(rows, c): v = _sample(rows, c); return bool(v) and sum(bool(EMAIL.match(x.lower())) for x in v) / len(v) > .6
def _is_phone(rows, c):
    v = _sample(rows, c)
    return bool(v) and not NOT_PHONE.search(c) and sum(bool(re.fullmatch(r"[+()\d\s.\-x]{7,}", x)) and 7 <= len(re.sub(r"\D", "", x)) <= 15 for x in v) / len(v) > .6
def classify(rows, c):
    """What does this column look like? 'email', 'phone', 'name' (person name by header) or None (use it as an exact-match key)."""
    if _is_email(rows, c): return "email"
    if _is_phone(rows, c): return "phone"
    if (FIRST.search(c) or LAST.search(c) or FULL.search(c)) and not NOT_PERSON.search(c): return "name"
    return None

def detect_roles(cols, rows):
    first = [c for c in cols if FIRST.search(c) and not NOT_PERSON.search(c)]; last = [c for c in cols if LAST.search(c) and not NOT_PERSON.search(c)]
    full = [c for c in cols if FULL.search(c) and not NOT_PERSON.search(c) and c not in first + last]
    return {"email": [c for c in cols if _is_email(rows, c)], "phone": [c for c in cols if _is_phone(rows, c)],
            "name": (first[:1] + last[:1]) if first and last else full[:1]}

IDLIKE = re.compile(r"(tax|vat|ssn|passport|licen[cs]e|national|duns|ein|_id$|^id$|_no$|_ref$|^ref|code|number|key)", re.I)
def id_like_columns(cols, rows, roles):
    """Columns that look like identifiers (tax id, customer code, reference...) and repeat across records: suggested as exact rules."""
    used = set(roles["email"] + roles["phone"] + roles["name"]); out = []
    for c in cols:
        if c in used or not IDLIKE.search(c) or re.search(r"(date|created|modified|updated|postal|zip|country|state|status)", c, re.I): continue
        v = [r[c].strip() for r in rows if r[c].strip() and r[c].strip().lower() not in ("n/a", "na", "none", "null", "-")]
        if len(v) >= 0.05 * len(rows) and 1 < len(set(v)) < len(v): out.append(c)
    return out

JUNK = {"test","demo","asdf","xxx","xx","na","none","null","unknown","user","account","sample","dummy","tbd","admin","noname","doe","abc","qwerty"}
def is_junk(tokens): return len(tokens) < 2 or len(set(tokens)) == 1 or bool(set(tokens) & JUNK)     # test or placeholder names never link people

def name_norm(s):
    if "," in s: x, y = s.split(",", 1); s = y + " " + x
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    t = re.findall(r"[a-z]+", s.lower()); return "" if is_junk(t) else " ".join(sorted(t))
def phone_norm(s): d = re.sub(r"\D", "", s); return d[-10:] if len(d) >= 7 else ""
def variants(s): return {s} | {s[:i] + s[i+1:] for i in range(len(s))}
def ed1(x, y):
    if x == y: return True
    if abs(len(x) - len(y)) > 1: return False
    if len(x) > len(y): x, y = y, x
    i = 0
    while i < len(x) and x[i] == y[i]: i += 1
    return x[i+1:] == y[i+1:] if len(x) == len(y) else x[i:] == y[i+1:]

def ckey(r, cs):                                 # custom exact rule: all chosen columns must be filled and equal
    v = tuple(re.sub(r"\s+", " ", r[c].strip().lower()) for c in cs)
    return v if all(v) else None

def run(cols, rows, roles, approved, cap=50, ignore_generic=True, verify_n=300, custom=(), name_with=()):
    N = len(rows)
    def email_norm(s):
        s = s.strip().lower()
        return s if EMAIL.match(s) and not (ignore_generic and s.split("@")[0] in GENERIC) else ""
    recs = [dict(emails={e for e in (email_norm(r[c]) for c in roles["email"]) if e},
                 phones={p for p in (phone_norm(r[c]) for c in roles["phone"]) if p},
                 nn=name_norm(" ".join(r[c] for c in roles["name"])) if roles["name"] else "",
                 ck=[ckey(r, cs) for cs in custom], wk=[ckey(r, (c,)) for c in name_with]) for r in rows]
    cc = [collections.Counter(r["ck"][k] for r in recs if r["ck"][k]) for k in range(len(custom))]
    cn = collections.Counter(r["nn"] for r in recs if r["nn"])
    ce = collections.Counter(e for r in recs for e in r["emails"]); cp = collections.Counter(p for r in recs for p in r["phones"])
    vmap = collections.defaultdict(set)
    for n in cn:
        if cn[n] <= cap:
            for v in variants(n): vmap[v].add(n)
    gnn = [collections.Counter((r["wk"][k], r["nn"]) for r in recs if r["wk"][k] and r["nn"]) for k in range(len(name_with))]
    wmap = [collections.defaultdict(set) for _ in name_with]
    for k in range(len(name_with)):
        for (g, n) in gnn[k]:
            if cn[n] <= cap:
                for v in variants(n): wmap[k][(g, v)].add(n)
    def passes(r):
        ok = []
        if "email" in approved and any(2 <= ce[e] <= cap for e in r["emails"]): ok.append("same email")
        if "phone" in approved and any(2 <= cp[p] <= cap for p in r["phones"]): ok.append("same phone")
        n = r["nn"]
        if "name1" in approved and n and cn[n] <= cap and (cn[n] >= 2 or any(vmap[v] - {n} for v in variants(n) if v in vmap)): ok.append("name within 1 edit")
        for k, cs in enumerate(custom):
            if r["ck"][k] and 2 <= cc[k][r["ck"][k]] <= cap: ok.append("same " + " + ".join(cs))
        n = r["nn"]
        for k, c in enumerate(name_with):                 # name within 1 edit AND same value in column c
            g = r["wk"][k]
            if g and n and cn[n] <= cap and (gnn[k][(g, n)] >= 2 or any(wmap[k][(g, v)] - {n} for v in variants(n))): ok.append(f"name 1-edit + same {c}")
        return ok
    res = [passes(r) for r in recs]
    kept = [i for i in range(N) if res[i]]; removed = [i for i in range(N) if not res[i]]
    def real_match(x, y):
        if "email" in approved and any(ce[e] <= cap for e in x["emails"] & y["emails"]): return True
        if "phone" in approved and any(cp[p] <= cap for p in x["phones"] & y["phones"]): return True
        if any(x["ck"][k] and x["ck"][k] == y["ck"][k] and cc[k][x["ck"][k]] <= cap for k in range(len(custom))): return True
        if any(x["wk"][k] and x["wk"][k] == y["wk"][k] and x["nn"] and y["nn"] and cn[x["nn"]] <= cap and cn[y["nn"]] <= cap and ed1(x["nn"], y["nn"]) for k in range(len(name_with))): return True
        return bool("name1" in approved and x["nn"] and y["nn"] and cn[x["nn"]] <= cap and cn[y["nn"]] <= cap and ed1(x["nn"], y["nn"]))
    random.seed(1); chk = random.sample(removed, min(verify_n, len(removed)))
    bad = sum(1 for i in chk for j in range(N) if j != i and real_match(recs[i], recs[j]))
    by_email = collections.defaultdict(list)
    for i, r in enumerate(recs):
        for e in r["emails"]: by_email[e].append(i)
    yel = next(((v[0], v[1]) for v in by_email.values() if len(v) == 2 and recs[v[0]]["nn"] and recs[v[0]]["nn"] == recs[v[1]]["nn"] and res[v[0]] and res[v[1]]), ())
    def fits(r): return any(all(t in e.split("@")[0] for t in r["nn"].split()) for e in r["emails"])
    pool = [i for i in removed if recs[i]["emails"] and recs[i]["phones"] and recs[i]["nn"] and fits(recs[i])]
    pink = pool[:5]
    return dict(N=N, kept=kept, removed=removed, res=res, verified=len(chk), bad=bad, yellow=yel, pink=pink, pink_pool=pool)

YEL = PatternFill(fill_type="solid", start_color="FFFDFD96", end_color="FFFDFD96")
PINK = PatternFill(fill_type="solid", start_color="FFF8BBD0", end_color="FFF8BBD0")
def to_xlsx(cols, rows, idx, why, summary, mark=(), fill=None):
    """Fast writer (write-only workbook). Marked rows get the colour; the file opens on the first marked row."""
    from openpyxl.cell import WriteOnlyCell
    wb = Workbook(write_only=True); ws = wb.create_sheet("records"); ws.freeze_panes = "A2"
    pos = {i: k + 2 for k, i in enumerate(idx)}; mk = set(mark)
    if mark and any(i in pos for i in mark): ws.sheet_view.topLeftCell = "A%d" % max(min(pos[i] for i in mark if i in pos) - 2, 1)
    ws.append(cols + ["why"])
    for i in idx:
        vals = [rows[i][c] for c in cols] + [why(i)]
        if i in mk:
            cells = []
            for v in vals: c_ = WriteOnlyCell(ws, value=v); c_.fill = fill; cells.append(c_)
            ws.append(cells)
        else: ws.append(vals)
    s = wb.create_sheet("summary")
    for row in summary: s.append(list(row))
    buf = io.BytesIO(); wb.save(buf); return buf.getvalue()

import os, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(tempfile.gettempdir(), "contact_matching")           # outside the project folder: nothing is written next to your code
STEP_DIR = {1: "step1_lossless", 2: "step2_deterministic", 3: "step3_probabilistic", 4: "step4_fuzzy", 5: "step5_review", 6: "step6_active"}
def save_output(step, filename, data, sub="output"):
    """Keep a copy of each generated file in the system temp folder (not in the project). Returns the folder."""
    folder = os.path.join(OUT, STEP_DIR[step], sub); os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, filename), "wb") as f: f.write(data)
    return folder

VIEW_DIR = os.path.join(OUT, "view")
def save_view(name, cols, rows, idx, extras=()):
    """Write the records of one result for the 'View' page (opened in a new browser tab). extras = [(header, function of record id)]."""
    os.makedirs(VIEW_DIR, exist_ok=True)
    with open(os.path.join(VIEW_DIR, name + ".csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(list(cols) + [h for h, _ in extras])
        for i in idx: w.writerow([rows[i][c] for c in cols] + [fn(i) for _, fn in extras])
    return name

def pink_near(r, anchor_rows):
    """5 removed records (no possible match), taken from rows close to the example person so both colours show on one screen."""
    if not anchor_rows or not r.get("pink_pool"): return r["pink"]
    a = min(anchor_rows); return sorted(sorted(r["pink_pool"], key=lambda i: abs(i - a))[:5])

def highlight_input(path, yellow, pink):
    """Mark the examples inside the input workbook itself (no extra sheet): yellow = the person followed through every step, pink = removed records (no possible match)."""
    wb = load_workbook(path); ws = wb.worksheets[0]
    if "examples" in wb.sheetnames: del wb["examples"]
    for row in ws.iter_rows(min_row=2):
        for c in row: c.fill = PatternFill(fill_type=None)                    # clear old marks so reruns are clean
    for ids, fill in ((pink, PINK), (yellow, YEL)):
        for i in ids:
            for c in ws[i + 2]: c.fill = fill
    shown = [i + 2 for i in list(pink) + list(yellow)]
    if shown: ws.sheet_view.topLeftCell = "A%d" % max(min(shown) - 3, 1)      # the file opens where the examples are
    wb.save(path)
