"""Step 6 logic, following the deck (slides 18 and 22): three tests and one gate give each person one of four states, with the reasons.
  Existence : is the person still reachable?     (email not bounced, status not 'left')
  Relevance : does the role still fit?           (title contains one of the words)
  Engagement: any recent interaction?            (a date within N days, or an activity count)
  Gate      : is the source fresh enough to conclude anything from silence?
States: Active, Likely Active, Unknown, Likely Stale. The tests and their values are chosen on the page. A person = all records matched together."""
from datetime import date, datetime

STATES = ["Active", "Likely Active", "Unknown", "Likely Stale"]

def parse_day(s):
    s = (s or "").strip()[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y"):
        try: return datetime.strptime(s, fmt).date()
        except ValueError: pass
    return None

def _num(s):
    try: return float(s)
    except (TypeError, ValueError): return None

def gate_ok(rows, r, as_of):
    """The source is fresh when its newest date is within the freshness limit. No freshness column chosen: the gate is open."""
    if not r.get("fresh_col"): return True, ""
    ds = [d for d in (parse_day(x.get(r["fresh_col"])) for x in rows) if d]
    if not ds: return False, f"no dates in {r['fresh_col']}"
    age = (as_of - max(ds)).days
    return age <= r["sla_days"], f"newest {r['fresh_col']} is {age} days old (limit {r['sla_days']})"

def decide(person_of, rows, r, as_of):
    """Returns {person id: (state, why, [record indexes])}."""
    gate, gate_why = gate_ok(rows, r, as_of)
    people = {}
    for i, p in person_of.items(): people.setdefault(p, []).append(i)
    out = {}
    for p, idx in people.items():
        recs = [rows[i] for i in idx]; why = []
        ds = [parse_day(x.get(r["date_col"])) for x in recs] if r.get("date_col") else []
        ds = [d for d in ds if d]; since = min(max((as_of - d).days, 0) for d in ds) if ds else None
        cnt = r.get("count_col") and any((_num(x.get(r["count_col"])) or 0) >= r["min_count"] for x in recs)
        recent = since is not None and since <= r["days"]
        engaged = bool(recent or cnt)
        if recent: why.append(f"activity {since} days ago")
        if cnt: why.append(f"{r['count_col']} >= {r['min_count']}")
        ex = None
        if r.get("bounce_col") or r.get("gone_col"):
            ok = [not (r.get("bounce_col") and x.get(r["bounce_col"], "").strip() in r["bounce_vals"]) and not (r.get("gone_col") and x.get(r["gone_col"], "").strip() in r["gone_vals"]) for x in recs]
            ex = any(ok); why.append("reachable" if ex else "email bounced or person marked as left")
        rel = None
        if r.get("title_col") and r.get("title_words"):
            rel = any(w in x.get(r["title_col"], "").lower() for x in recs for w in r["title_words"]); why.append("role fits" if rel else "role does not fit")
        if engaged and ex is not False and rel is not False: state = "Active"
        elif engaged: state = "Likely Active"
        elif since is None: state = "Unknown"; why.append("no activity date on any record")
        elif not gate: state = "Unknown"; why.append("source too old to conclude from silence: " + gate_why)
        elif ex is False: state = "Likely Stale"
        elif since <= 2 * r["days"]: state = "Likely Active"; why.append(f"last activity {since} days ago, older than {r['days']} days")
        else: state = "Likely Stale"; why.append(f"no activity for {since} days")
        out[p] = (state, "; ".join(why), idx)
    return out
