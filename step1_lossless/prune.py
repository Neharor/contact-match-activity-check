"""Step 1 from the command line, same engine as the app.
Run:  python prune.py [input/contact_100k.xlsx] [--sample 300]
Reads one file as it is, writes to the system temp folder (printed at the end), step1_removed_no_possible_match.xlsx and step1_kept_possible_match.xlsx,
and marks the examples in the input file (pale yellow = 2 people, 5 records each (the second has a Fuzzy link), pale pink = 5 removed records (no possible match))."""
import argparse, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import dpf, engine
from openpyxl import load_workbook
from openpyxl.styles import PatternFill

ap = argparse.ArgumentParser(); ap.add_argument("input", nargs="?", default="input/contact_100k.xlsx"); ap.add_argument("--sample", type=int, default=300)
a = ap.parse_args(); here = os.path.dirname(os.path.abspath(__file__))
path = a.input if os.path.isabs(a.input) else os.path.join(here, a.input)
cols, rows = engine.load_table(open(path, "rb").read(), os.path.basename(path))
roles = engine.detect_roles(cols, rows); print("columns found:", roles)
rules = {k for k, (_, role) in engine.RULES.items() if roles[role]}
r = engine.run(cols, rows, roles, rules, 50, True, a.sample)
r["yellow"] = tuple(dpf.pick_example(cols, rows, roles, r["kept"], (), (), 50, True)) or r["yellow"]       # one person followed through every step
r["pink"] = engine.pink_near(r, r["yellow"])
print(f"records {r['N']} | removed (no possible match) {len(r['removed'])} | kept (possible match) {len(r['kept'])} | missed {r['bad']} of {r['verified']} checked")
summary = [("Input file", os.path.basename(path)), ("Records in", r["N"]), ("Possible match", len(r["kept"])), ("No possible match", len(r["removed"])),
           ("Removed records verified by brute force", r["verified"]), ("Matches found in verification", r["bad"]), ("Columns used", str(roles)),
           ("Rules", ", ".join(engine.RULES[k][0] for k in sorted(rules)))]
engine.save_output(1, "step1_removed_no_possible_match.xlsx", engine.to_xlsx(cols, rows, r["removed"], lambda i: "no approved rule can match this record", summary, r["pink"], engine.PINK))
print("saved in", engine.save_output(1, "step1_kept_possible_match.xlsx", engine.to_xlsx(cols, rows, r["kept"], lambda i: ", ".join(r["res"][i]), summary, r["yellow"], engine.YEL)))
