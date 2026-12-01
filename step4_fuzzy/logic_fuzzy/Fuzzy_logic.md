# Step 4: Fuzzy matching. The logic we used

Short version for your lead: **two records are linked only when their names are similar by a standard measure (spelling, nickname, sound, initials) AND a second, independent field agrees. A similar name on its own goes to a person to review.**

## 1. What this step does

Steps 2 and 3 handle exact keys and weighted evidence. Step 4 takes the records still waiting (4,664) and looks for the same person written differently: a typo, a nickname, a name in another order, a missing middle name. Because names alone are a weak signal, it never links on the name by itself.

## 2. The steps in our code (`dpf.py`, method `fuzzy`)

1. **Find possible partners.** Two records are compared only if they share a word of at least 4 letters, or a Soundex (sounds-like) code of a word. A group of more than 50 records sharing a key is skipped (too common to mean anything).
2. **Clean the names first.** Lower case, accents removed, words sorted so "Last, First" and "First Last" are the same, nicknames mapped to one form (Bob and Robert both become robert), and test names such as "Test Test" are ignored.
3. **Check if the names are similar.** A pair passes if ANY of these is true:

| Test | Passes when | Library |
|---|---|---|
| Jaro-Winkler, word by word | every word has a partner with similarity 0.92 or more | RapidFuzz |
| Levenshtein similarity | whole name 0.85 or more (about 1 edit in 7 letters) | RapidFuzz |
| Token set ratio | one name is the other plus a word (a middle name), 95 or more, and both have 2+ words | RapidFuzz |
| Soundex | the sounds-like codes of all words are the same | jellyfish |
| Nickname table | already applied in step 2 | our list of 53 nicknames |

4. **Look for a second field.** The names alone are not enough. At least one of these must agree: phone, email, a column you added, or a **company email domain**. Free-mail domains (gmail and similar) and any domain shared by more than 50 records do not count, because they say nothing about one company. In the contact file `aldervane.com` is used by 1,649 records, so it does not count.
5. **Decide.** Similar name and a second field agrees: link. Similar name but no second field: add to the review list. Linking is refused if the two groups hold different names, or the new group would exceed 50 records.

## The exact code we run

Everything below is copied from `frontend/dpf.py`, so it is exactly what ran on the contact file.

### Settings in the code
```python
FREE = {"gmail.com","yahoo.com","hotmail.com","outlook.com","aol.com","icloud.com","live.com","msn.com","proton.me","protonmail.com"}
MERGE_P, REVIEW_P = 0.99, 0.03          # match probability: link at or above 0.99, send to a person between 0.03 and 0.99
RECALL = 0.8                            # share of true matching pairs that the deterministic rules find (an assumption, see logic_prob)
NAME_LEVELS = ["same name", "very close (Jaro-Winkler >= 0.92 or initials)", "close (Jaro-Winkler >= 0.80)", "different name"]
YESNO = ["agree", "differ"]
SUFFIX = {"jr", "sr", "ii", "iii", "iv"}
```

### Cleaning the names (nickname table and sounds-like code)
```python
def canon(nn): return " ".join(sorted(NICK.get(t, t) for t in nn.split()))
```
The nickname table is `NICK` in `dpf.py` (53 entries). Names are also lower-cased, accent-stripped, sorted by word, and test names such as "Test Test" are dropped in `engine.name_norm`.

### Is the name similar? (the tests)
```python
def name_sim(a, b):                        # every word of one name must have a near match in the other (a shared surname alone must not make two people look alike)
    ta, tb = a.split(), b.split()
    best = lambda s, t: min(max(JaroWinkler.normalized_similarity(p, q) for q in t) for p in s)
    return min(best(ta, tb), best(tb, ta))

def initials_match(a, b):                  # "M. F. Ngo" vs "Mai Ngo": the short form uses initials, and every full word of it is in the other name
    ta, tb = [t for t in a.split() if t not in SUFFIX], [t for t in b.split() if t not in SUFFIX]
    for s, l in ((ta, tb), (tb, ta)):
        ini, full = [t for t in s if len(t) == 1], [t for t in s if len(t) > 1]
        if ini and full and set(full) <= set(l) and any(t[0] in ini for t in l if t not in full): return True
    return False

def _fuzzy_why(self, x, y):                                  # which similarity test the two names pass, or None
    a, b = x["cn"], y["cn"]
    jw = name_sim(a, b)
    if jw >= .92: return f"every word matches, Jaro-Winkler {jw:.2f}"
    lv = Levenshtein.normalized_similarity(a, b)
    if lv >= .85: return f"Levenshtein similarity {lv:.2f}"
    if min(len(a.split()), len(b.split())) >= 2 and fuzz.token_set_ratio(a, b) >= 95: return "same words, one extra or missing"
    if x["sx"] and x["sx"] == y["sx"]: return "sounds the same (Soundex)"
    return None
```

### The step itself (partners, second field, decision)
```python
def fuzzy(self):
    """Name similarity from standard measures (Jaro-Winkler, Levenshtein, token set, Soundex, nickname table), and a second field must agree before two records are linked."""
    recs, ids, cap = self.recs, self.ids, self.cap; todo = self.unresolved(); stage = "Fuzzy"
    dom = collections.Counter(e.split("@")[1] for i in ids for e in recs[i]["emails"])
    common = {k for k, v in dom.items() if v > cap} | FREE                   # a domain shared by more than `cap` records says nothing about the company (it is the client's own, or free mail)
    keys = lambda r: [t for t in r["cn"].split() if len(t) >= 4] + [s for s in r["sx"]]
    block = collections.defaultdict(list)
    for i in ids:
        for k in set(keys(recs[i])): block[k].append(i)
    for a in todo:
        x = recs[a]
        if not x["cn"]: continue
        seen, found = {a}, False
        for k in set(keys(x)):
            if len(block[k]) > cap: continue
            for b in block[k]:
                if b in seen: continue
                seen.add(b); y = recs[b]; why = self._fuzzy_why(x, y)
                if not why: continue
                other = [("phone" if f == "phone" else "email" if f == "email" else f) for f, l in levels(x, y).items() if f != "name" and l == 0]
                if ({e.split("@")[1] for e in x["emails"]} - common) & ({e.split("@")[1] for e in y["emails"]} - common): other.append("company domain")
                if other: self.union(a, b, f"similar name ({why}) + {', '.join(other)}"); found = True; break
                self.review.append((a, b, 0.0, f"similar name ({why}) but no second field agrees"))
            if found: break
    sz = self.sizes(); new = [i for i in todo if sz[i] > 1]
    for i in new: self.stage_of[i] = stage
    self.done = 3; self.stats.append((stage, len(todo), len(new))); return self.stats[-1]
```

### A link is refused if it would mix different names or build a big group
```python
def cn_compatible(p, q): return p == q or initials_match(p, q) or name_sim(p, q) >= .92

def union(self, a, b, why):
    ra, rb = self.find(a), self.find(b)
    if ra != rb:
        if self.gsize[ra] + self.gsize[rb] > self.cap:             # chains of links must not build one huge group: send to review instead
            self.review.append((a, b, 0.0, f"linking would make a group of more than {self.cap} records ({why})")); return
        na, nb = self.gnames[ra], self.gnames[rb]
        if any(not cn_compatible(p, q) for p in na for q in nb):      # a nameless record must not bridge two different people
            self.review.append((a, b, 0.0, f"linking would put different names in one group ({why})")); return
        lo, hi = min(ra, rb), max(ra, rb); self.parent[hi] = lo; self.gsize[lo] += self.gsize[hi]; self.gnames[lo] = na | nb
    for i in (a, b): self.why.setdefault(i, why)
```

## 3. Worked sample (real records from the file)

These three records are one person. Step 2 linked rows 3, 4; Step 3 did not link row 2; Step 4 did.

| File row | Name | Email | Phone | Company |
|---|---|---|---|---|
| 2 | Bianca Martins | bianca.martins@aldervane.com.br | +5511904059192 | Aldervane Brasil Services S.A. |
| 3 | Bianca Martins | bianca.martins2@aldervane.com | 119.746.53313 | Aldervane Brasil Services S.A. |
| 4 | Bianca Martins | bianca.martins2@aldervane.com.br | +5511974653313 | Aldervane Brasil Services S.A. |

- Row 2 against row 3: name test passed: **every word matches, Jaro-Winkler 1.00**. Sounds-like codes: ('B520', 'M635') and ('B520', 'M635').
- Second field: **company domain**.
- Result: row 2 joins the group. Recorded reason: `similar name (every word matches, Jaro-Winkler 1.00) + company domain`.

### Sample of a pair that is NOT linked

| File row | Name | Email | Phone | Company |
|---|---|---|---|---|
| 10 | Ahmed Nasser | Ahmed.nasser@aldervane.com | 00971505695509 | Aldervane Mining |
| 9 | Ahmed Nasser | anasser+sales@aldervanemining.com | +97146804946 | Aldervane Mining LLC |

The names are the same, but phones differ and emails are different (email domains: aldervane.com and aldervanemining.com), so no second field agrees. This pair goes to the review list, and a person decides in Step 5.

## 4. Result on the contact file

- Step 4 received 4,664 records and **linked 19**. 3,597 similar-name pairs without a second field went to review.
- Why so few links: after Steps 2 and 3, most pairs with similar names have no second field that agrees (no shared phone, no rare email domain). We chose not to link them on the name alone.
- Thresholds (0.92, 0.85, 95) are starting points, not tuned on this data.
- Common names remain a risk: two different people with the same name and a shared rare domain would be linked.
