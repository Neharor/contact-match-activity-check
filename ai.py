"""Optional AI step: suggest column roles and rules from a PROFILE (no real rows are sent).
Needs the environment variable GROQ_API_KEY. Model: GROQ_MODEL (default openai/gpt-oss-120b)."""
import json, os, urllib.request, urllib.error
from engine import RULES

def available(): return bool(os.environ.get("GROQ_API_KEY"))

def suggest(profile, roles, note):
    allowed = {k: v[0] for k, v in RULES.items()}
    prompt = ("You help a data steward choose matching rules for one table of contacts.\n"
              "You only see a profile: per column the fill %, distinct count and the SHAPE of 3 values (a=letter, 9=digit).\n"
              f"Allowed rule types (use only these keys): {json.dumps(allowed)}.\n"
              f"Detected column roles: {json.dumps(roles)}.\nProfile: {json.dumps(profile)}\n"
              f"Steward's note (may be empty): {note or 'none'}\n"
              'Reply with JSON only: {"rules":[{"type":"<allowed key>","reason":"<one short sentence>"}]}. '
              "Also allowed: {\"type\":\"exact_columns\",\"columns\":[\"<existing column>\"],\"reason\":\"...\"} for an exact match on one or more existing columns "
              "(for example a tax id or customer code, or name + phone). Suggest only rules the columns support. Do not invent rule types.")
    body = json.dumps({"model": os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b"), "temperature": 0,
                       "response_format": {"type": "json_object"}, "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request("https://api.groq.com/openai/v1/chat/completions", body,
                                 {"Authorization": "Bearer " + os.environ["GROQ_API_KEY"], "Content-Type": "application/json", "User-Agent": "pruning-demo/1.0"})
    try:
        out = json.load(urllib.request.urlopen(req, timeout=60))
        data = json.loads(out["choices"][0]["message"]["content"])
    except (urllib.error.URLError, KeyError, ValueError) as e:
        raise RuntimeError(f"AI call failed: {e}")
    names = {p["column"] for p in profile}
    keep = lambda r: r.get("type") in RULES or (r.get("type") == "exact_columns" and r.get("columns") and set(r["columns"]) <= names)
    return [r for r in data.get("rules", []) if keep(r)]       # anything outside the allowed list is dropped


def interpret(items, profile, actions):
    """The one AI option: turn the SME's sentences into the allowed actions. Only column names, the SME's sentences and the masked SHAPE of values are sent."""
    shape = {p["column"]: p["shape of 3 values"] for p in profile}
    prompt = ("A data steward wrote one plain-English sentence per column of a contact table, saying what the column is for.\n"
              f"Allowed actions (use exactly one of these strings): {json.dumps(list(actions))}.\n"
              "For 'Active: email bounced flag' give values = the values that mean bounced. For 'Active: status' give values = the statuses that mean the person left. "
              "For 'Active: job title' give values = role words. For 'Match: same value' give a group letter only if the steward says to match with other columns together.\n"
              f"Sentences: {json.dumps([dict(column=i['column'], sentence=i['instruction'], shape_of_values=shape.get(i['column'], '')) for i in items])}\n"
              'Reply with JSON only: {"rules":[{"column":"<column>","action":"<allowed action or null if unclear>","group":"<letter or null>","values":["..."]}]}. Do not invent columns or actions.')
    body = json.dumps({"model": os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b"), "temperature": 0, "response_format": {"type": "json_object"},
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request("https://api.groq.com/openai/v1/chat/completions", body,
                                 {"Authorization": "Bearer " + os.environ["GROQ_API_KEY"], "Content-Type": "application/json", "User-Agent": "pruning-demo/1.0"})
    try:
        data = json.loads(json.load(urllib.request.urlopen(req, timeout=60))["choices"][0]["message"]["content"])
    except (urllib.error.URLError, KeyError, ValueError) as e:
        raise RuntimeError(f"AI call failed: {e}")
    by = {i["column"]: i for i in items}; out = []
    for r in data.get("rules", []):
        if r.get("column") in by:
            out.append(dict(by[r["column"]], action=r.get("action") if r.get("action") in actions else None, group=(str(r["group"]).upper() if r.get("group") else None),
                            values=[str(v) for v in (r.get("values") or [])][:10], how="AI"))
    seen = {o["column"] for o in out}
    return out + [dict(i, action=None, group=None, values=[], how="AI") for c, i in by.items() if c not in seen]
