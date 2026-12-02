"""Steps 2-4: Deterministic -> Probabilistic -> Fuzzy, only on records that Step 1 kept.
Each stage works on what the stage before could not resolve. No real person data leaves the machine."""
import collections, functools, math, random, re
import numpy as np
import jellyfish
from rapidfuzz import fuzz
from rapidfuzz.distance import JaroWinkler, Levenshtein
import engine

NICK = {"bob":"robert","rob":"robert","bobby":"robert","robbie":"robert","bill":"william","will":"william","billy":"william","liz":"elizabeth","beth":"elizabeth",
        "betty":"elizabeth","kate":"katherine","kathy":"katherine","katie":"katherine","katharine":"katherine","jim":"james","jimmy":"james","mike":"michael",
        "dave":"david","steve":"steven","tom":"thomas","tony":"anthony","chris":"christopher","dan":"daniel","matt":"matthew","joe":"joseph","jon":"john",
        "johnny":"john","sue":"susan","jen":"jennifer","jenny":"jennifer","andy":"andrew","alex":"alexander","nick":"nicholas","sam":"samuel","ben":"benjamin",
        "pat":"patrick","rick":"richard","dick":"richard","rich":"richard","ted":"edward","ed":"edward","charlie":"charles","chuck":"charles","peggy":"margaret",
        "maggie":"margaret","meg":"margaret","debby":"deborah","deb":"deborah","hank":"henry","harry":"henry","jack":"john","larry":"lawrence","ken":"kenneth"}
FREE = {"gmail.com","yahoo.com","hotmail.com","outlook.com","aol.com","icloud.com","live.com","msn.com","proton.me","protonmail.com"}
MERGE_P, REVIEW_P = 0.85, 0.03          # match probability: link at or above 0.85, send to a person between 0.03 and 0.85
M_MAX = 0.999                           # the largest value m can take (it is a probability, so it must stay below 1)
RECALL = 0.8                            # share of true matching pairs that the deterministic rules find (an assumption, see logic_prob)

def canon(nn): return " ".join(sorted(NICK.get(t, t) for t in nn.split()))

def make(cols, rows, roles, idx, custom, name_with, ignore_generic=True):
    recs = {}
    for i in idx:
        r = rows[i]
        emails = {e for e in (engine.EMAIL.match(r[c].strip().lower()) and r[c].strip().lower() for c in roles["email"]) if e
                  and not (ignore_generic and e.split("@")[0] in engine.GENERIC)}
        nn = engine.name_norm(" ".join(r[c] for c in roles["name"])) if roles["name"] else ""
        recs[i] = dict(emails=emails, phones={p for p in (engine.phone_norm(r[c]) for c in roles["phone"]) if p}, nn=nn, cn=canon(nn), sx=tuple(sorted(jellyfish.soundex(t) for t in canon(nn).split())),
                       ck=[engine.ckey(r, cs) for cs in custom], wk=[engine.ckey(r, (c,)) for c in name_with])
    return recs

NAME_LEVELS = ["same name", "very close (Jaro-Winkler >= 0.92 or initials)", "close (Jaro-Winkler >= 0.80)", "different name"]
YESNO = ["agree", "differ"]
SUFFIX = {"jr", "sr", "ii", "iii", "iv"}
def initials_match(a, b):                  # "M. F. Ngo" vs "Mai Ngo": the short form uses initials, and every full word of it is in the other name
    ta, tb = [t for t in a.split() if t not in SUFFIX], [t for t in b.split() if t not in SUFFIX]
    for s, l in ((ta, tb), (tb, ta)):
        ini, full = [t for t in s if len(t) == 1], [t for t in s if len(t) > 1]
        if ini and full and set(full) <= set(l) and any(t[0] in ini for t in l if t not in full): return True
    return False
def name_sim(a, b):                        # every word of one name must have a near match in the other (a shared surname alone must not make two people look alike)
    ta, tb = a.split(), b.split()
    best = lambda s, t: min(max(JaroWinkler.normalized_similarity(p, q) for q in t) for p in s)
    return min(best(ta, tb), best(tb, ta))
def cn_compatible(p, q, jw=.92): return p == q or initials_match(p, q) or name_sim(p, q) >= jw
def name_level(x, y):                      # 0 same, 1 very close, 2 close, 3 different (None if a name is missing)
    if not x["nn"] or not y["nn"]: return None
    if x["cn"] == y["cn"]: return 0
    if initials_match(x["cn"], y["cn"]): return 1
    jw = name_sim(x["cn"], y["cn"])
    return 1 if jw >= .92 else 2 if jw >= .80 else 3
def levels(x, y):                          # field -> comparison level; a field missing on either side is left out
    out = {}
    if x["emails"] and y["emails"]: out["email"] = 0 if x["emails"] & y["emails"] else 1
    if x["phones"] and y["phones"]: out["phone"] = 0 if x["phones"] & y["phones"] else 1
    n = name_level(x, y)
    if n is not None: out["name"] = n
    for k, (p, q) in enumerate(zip(x["ck"], y["ck"])):
        if p and q: out[f"custom{k}"] = 0 if p == q else 1
    for k, (p, q) in enumerate(zip(x["wk"], y["wk"])):
        if p and q: out[f"with{k}"] = 0 if p == q else 1
    return out

@functools.lru_cache(maxsize=2_000_000)
def _text_why(a, b, sxa, sxb):
    """The name tests (Jaro-Winkler, initials, Levenshtein, token-set ratio, Soundex) on two canonical names. Cached by the two names."""
    jw = name_sim(a, b)
    if jw >= .92: return f"every word matches, Jaro-Winkler {jw:.2f}"
    if initials_match(a, b): return "initials match the full name"
    lv = Levenshtein.normalized_similarity(a, b)
    if lv >= .85: return f"Levenshtein similarity {lv:.2f}"
    if min(len(a.split()), len(b.split())) >= 2 and fuzz.token_set_ratio(a, b) >= 95: return "same words, one extra or missing (token-set ratio)"
    if sxa and sxa == sxb: return "sounds the same (Soundex)"
    return None

class Funnel:
    """Holds the state between the three steps, so each step can be its own page."""
    def __init__(self, cols, rows, roles, kept, custom=(), name_with=(), cap=50, ignore_generic=True, prob=None, det=None):
        self.ignore_generic = ignore_generic
        self.det = det or {}                      # the SME's Step 2 setting from the rules sheet
        self.prob = prob or {}                    # the SME's weights and thresholds from the rules file (empty = learn everything)
        self.cols, self.rows, self.cap, self.custom, self.name_with = cols, rows, cap, list(custom), list(name_with)
        self.recs = make(cols, rows, roles, kept, custom, name_with, ignore_generic)
        self.ids = list(self.recs); self.parent = {i: i for i in self.ids}; self.gsize = {i: 1 for i in self.ids}
        self.gnames = {i: ({self.recs[i]["cn"]} if self.recs[i]["cn"] else set()) for i in self.ids}      # the names inside each group
        self.stage_of, self.why, self.review, self.done = {}, {}, [], 0       # done = how many steps have run
        self.stats = []
        def name_ok(a, b, n):                       # a shared phone or email links people only if their names agree;
            if not self.det.get("names_agree", True): return True          # the SME chose that a shared email or phone always links
            lv = name_level(self.recs[a], self.recs[b])   # a missing name is trusted only in a small group (a big one is probably a shared line)
            return lv in (0, 1) or (lv is None and n <= 4)
        self.name_ok = name_ok
    def find(self, a):
        while self.parent[a] != a: self.parent[a] = self.parent[self.parent[a]]; a = self.parent[a]
        return a
    def union(self, a, b, why, jw=.92, alike=None):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            if self.gsize[ra] + self.gsize[rb] > self.cap:             # chains of links must not build one huge group: send to review instead
                self.review.append((a, b, 0.0, f"linking would make a group of more than {self.cap} records ({why})")); return
            na, nb = self.gnames[ra], self.gnames[rb]
            if any(not (cn_compatible(p, q, jw) or (alike is not None and alike(p, q))) for p in na for q in nb):      # a nameless record must not bridge two different people
                self.review.append((a, b, 0.0, f"linking would put different names in one group ({why})")); return
            lo, hi = min(ra, rb), max(ra, rb); self.parent[hi] = lo; self.gsize[lo] += self.gsize[hi]; self.gnames[lo] = na | nb
        for i in (a, b): self.why.setdefault(i, why)
    def sizes(self): c = collections.Counter(self.find(i) for i in self.ids); return {i: c[self.find(i)] for i in self.ids}
    def unresolved(self): sz = self.sizes(); return [i for i in self.ids if sz[i] == 1]
    def groups(self, key_of):                                   # key -> record ids (keys shared by 2..cap records)
        g = collections.defaultdict(list)
        for i in self.ids:
            for k in key_of(self.recs[i]): g[k].append(i)
        return [v for v in g.values() if 2 <= len(v) <= self.cap]
    def _close(self, stage, before):                             # records that joined a group in this stage
        sz = self.sizes(); new = [i for i in self.ids if sz[i] > 1 and i not in self.stage_of and i in before]
        for i in new: self.stage_of[i] = stage
        return new

    def deterministic(self):
        recs = self.recs; before = set(self.ids); stage = "Deterministic"
        if self.det.get("rules"): return self._deterministic_sme(before, stage)       # the SME chose the columns and wrote the rules for this step
        use = self.det.get("use", {})                               # the SME can leave a rule out of this step
        for g in (self.groups(lambda r: r["emails"]) if use.get("email", True) else []):                # a shared email links people only if their names agree too
            for a in g:
                for b in g:
                    if a < b and self.name_ok(a, b, len(g)): self.union(a, b, "same email")
        for k, cs in enumerate(self.custom):
            if not (use.get("custom", [True] * len(self.custom)) + [True] * len(self.custom))[k]: continue
            for g in self.groups(lambda r, k=k: [r["ck"][k]] if r["ck"][k] else []):
                for j in g[1:]: self.union(g[0], j, "same " + " + ".join(cs))
        for g in (self.groups(lambda r: r["phones"]) if use.get("phone", True) else []):                # a shared phone links only when the names do not clash
            for a in g:
                for b in g:
                    if a < b and self.name_ok(a, b, len(g)): self.union(a, b, "same phone")
        new = self._close(stage, before); self.done = 1
        sizes = collections.Counter(self.find(i) for i in self.ids); self.det_pairs = sum(s * (s - 1) // 2 for s in sizes.values())   # linked pairs, used for the prior
        self.stats.append((stage, len(self.ids), len(new))); return self.stats[-1]

    def _deterministic_sme(self, before, stage):
        """Exact matches on the columns the SME chose for this step: same email, same phone, same value in the chosen column(s)."""
        R, cap, rows = self.det["rules"], self.cap, self.rows; ids = self.ids
        def grp(keyfn):
            g = collections.defaultdict(list)
            for i in ids:
                for k in keyfn(i): g[k].append(i)
            return [v for v in g.values() if 2 <= len(v) <= cap]
        def emails(i):
            out = set()
            for c in R["email"]:
                e = rows[i][c].strip().lower()
                if engine.EMAIL.match(e) and not (self.ignore_generic and e.split("@")[0] in engine.GENERIC): out.add(e)
            return out
        phones = lambda i: {p for p in (engine.phone_norm(rows[i][c]) for c in R["phone"]) if p}
        for g in grp(emails):
            for a in g:
                for b in g:
                    if a < b and self.name_ok(a, b, len(g)): self.union(a, b, "same email")
        for cs in R["exact"]:
            for g in grp(lambda i, cs=cs: [engine.ckey(rows[i], cs)] if engine.ckey(rows[i], cs) else []):
                for j in g[1:]: self.union(g[0], j, "same " + " + ".join(cs))
        for g in grp(phones):
            for a in g:
                for b in g:
                    if a < b and self.name_ok(a, b, len(g)): self.union(a, b, "same phone")
        new = self._close(stage, before); self.done = 1
        sizes = collections.Counter(self.find(i) for i in ids); self.det_pairs = sum(s * (s - 1) // 2 for s in sizes.values())
        self.stats.append((stage, len(ids), len(new))); return self.stats[-1]

    def _candidates(self, todo):                                 # blocking: pairs that share an email, phone, name or custom value (same blocks as before)
        recs, cap = self.recs, self.cap; todo_set = set(todo); cand = collections.defaultdict(set)
        fns = [lambda r: r["emails"], lambda r: r["phones"], lambda r: [r["cn"]] if r["cn"] else []]
        fns += [lambda r, k=k: [r["ck"][k]] if r["ck"][k] else [] for k in range(len(self.custom))]
        for fn in fns:
            for g in self.groups(fn):
                for a in g:
                    if a in todo_set: cand[a].update(b for b in g if b != a)
        vmap = collections.defaultdict(set)
        for i in self.ids:
            if recs[i]["cn"]:
                for v in engine.variants(recs[i]["cn"]): vmap[v].add(i)
        for a in todo:
            n = recs[a]["cn"]
            if n:
                for v in engine.variants(n):
                    if 2 <= len(vmap[v]) <= cap: cand[a].update(b for b in vmap[v] if b != a)
        return sorted({(min(a, b), max(a, b)) for a in todo for b in cand[a]})

    def probabilistic(self):
        """Fellegi-Sunter, the way Splink trains it: u from random pairs, prior from the deterministic step, m learned by EM, term-frequency adjustment on names."""
        recs, ids = self.recs, self.ids; todo = self.unresolved(); todo_set = set(todo); stage = "Probabilistic"
        fields = ["email", "phone", "name"] + [f"custom{k}" for k in range(len(self.custom))] + [f"with{k}" for k in range(len(self.name_with))]
        fidx = {f: j for j, f in enumerate(fields)}; nlev = [4 if f == "name" else 2 for f in fields]
        def matrix(plist):
            L = np.full((len(plist), len(fields)), -1, dtype=np.int8)
            for r, (a, b) in enumerate(plist):
                for f, l in levels(recs[a], recs[b]).items(): L[r, fidx[f]] = l
            return L
        pairs = self._candidates(ids); L = matrix(pairs)                       # ALL blocked pairs train the model (it needs pairs with strong evidence to learn from); only records still waiting get linked
        # 1. u: how often two RANDOM records land on each level (random pairs are almost never matches)
        random.seed(1); rnd = [tuple(random.sample(ids, 2)) for _ in range(min(60000, len(ids) * 5))]; Lr = matrix(rnd)
        u = []
        for j in range(len(fields)):
            ok = Lr[:, j] >= 0; u.append((np.bincount(Lr[ok, j], minlength=nlev[j]) + 1.0) / (ok.sum() + nlev[j]))      # +1 smoothing: no level has zero chance
        # 2. prior lambda: chance two random records match, from the pairs the deterministic step linked, scaled up by an assumed recall
        npairs_all = len(ids) * (len(ids) - 1) / 2; lam = max(getattr(self, "det_pairs", 0) / npairs_all / RECALL, 1e-7)
        # 3. term frequency: agreeing on a rare full name is stronger evidence than agreeing on a common one
        cnt_cn = collections.Counter(recs[i]["cn"] for i in ids if recs[i]["cn"])
        adj = np.zeros(len(pairs)); ov = self.prob.get("weights", {})              # ov: the SME's weights, (field kind, level) -> bits
        for r, (a, b) in enumerate(pairs):
            if L[r, fidx["name"]] == 0 and ("name", 0) not in ov: adj[r] = math.log2(u[fidx["name"]][0] / max(cnt_cn[recs[a]["cn"]] / len(ids), 1e-6))
        # 4. m: EM, starting from a sensible guess; u and lambda stay fixed (anchors), as Splink recommends
        m0 = [np.array([.6, .2, .1, .1]) if n == 4 else np.array([.7, .3]) for n in nlev]; m = [x.copy() for x in m0]
        prior = math.log2(lam / (1 - lam))                                      # prior for ANY two random records: used when we score
        def posterior(m, lam_pairs, mask=slice(None)):
            Lm = L[mask]; lo = np.full(len(Lm), math.log2(lam_pairs / (1 - lam_pairs))) + adj[mask]
            for j in range(len(fields)):
                ok = Lm[:, j] >= 0; lo[ok] += np.log2(m[j][Lm[ok, j]] / u[j][Lm[ok, j]])
            return 1 / (1 + np.exp2(-np.clip(lo, -60, 60)))
        def em(mask, frozen):
            """One EM session on the pairs picked by mask. The fields the pairs were picked on cannot be learned from them, so they stay frozen (Splink trains the same way)."""
            Lm = L[mask]; mm = [x.copy() for x in m0]; lam_b = 0.1; its = 0
            for its in range(1, 51):
                p = posterior(mm, lam_b, mask); change = 0.0
                for j, f in enumerate(fields):
                    if f in frozen: continue
                    ok = Lm[:, j] >= 0; den = p[ok].sum()
                    if den <= 0: continue
                    new = np.maximum(np.array([p[Lm[:, j] == l].sum() for l in range(nlev[j])]) / den, 1e-4); new /= new.sum()
                    change = max(change, abs(new - mm[j]).max()); mm[j] = new
                lam_new = float(np.clip(p.mean(), 1e-4, .9)); change = max(change, abs(lam_new - lam_b)); lam_b = lam_new
                if change < 1e-4: break
            return mm, lam_b, its, int(len(Lm))
        # session A: pairs whose names are alike -> learns email, phone and your own columns.  session B: pairs that share an email or phone -> learns the name levels.
        nj = fidx["name"]; strong = (L[:, fidx["email"]] == 0) | (L[:, fidx["phone"]] == 0)
        mA, lamA, itA, nA = em(L[:, nj] <= 2, {"name"}) if (L[:, nj] <= 2).sum() >= 50 else (m0, 0.1, 0, 0)
        mB, lamB, itB, nB = em(strong, {"email", "phone"}) if strong.sum() >= 50 else (m0, 0.1, 0, 0)
        m = [x.copy() for x in mA]; m[nj] = mB[nj]; it = max(itA, itB); lam_b = lamB
        fell_back = []
        for j, f in enumerate(fields):                           # EM can wander to values that make no sense (Splink discussion 1629): agreement must be more likely among matches than levels below it
            if any(m[j][l] < m[j][l + 1] for l in range(nlev[j] - 1)) or m[j][0] <= u[j][0]: m[j] = m0[j].copy(); fell_back.append(f)
        src = {}
        for j, f in enumerate(fields):                           # the SME's weights replace what was learned: weight = log2(m / u), so m = u * 2^weight
            kind = "custom" if f.startswith(("custom", "with")) else f
            for l in range(nlev[j]):
                if (kind, l) in ov: m[j][l] = min(u[j][l] * 2 ** ov[(kind, l)], M_MAX); src[(f, l)] = "SME"                   # m is a probability: never above 1
            cw = getattr(self, "colw", {}).get(f)
            if cw and nlev[j] == 2:                                   # a weight the SME wrote for this very column: it sets how likely AGREEING is among true matches
                m[j][0] = min(u[j][0] * 2 ** cw[0], M_MAX); m[j][1] = 1 - m[j][0]                    # the two levels must add up to 1, so 'differ' follows from 'agree'
                src[(f, 0)] = src[(f, 1)] = "SME"
        p = posterior(m, 1 / (1 + 2 ** -prior))                              # final scores use the prior for random records, not the EM one
        self.model = dict(fields=fields, m=[x.tolist() for x in m], u=[x.tolist() for x in u], lam=lam, prior=prior, pairs=len(pairs), iterations=it,
                          det_pairs=getattr(self, "det_pairs", 0), n=len(ids), cnt_cn=cnt_cn, lam_blocked=lam_b, em_pairs=(nA, nB), fell_back=fell_back, sme=src)
        best = {}
        for r, (a, b) in enumerate(pairs):
            for x, y in ((a, b), (b, a)):
                if x in todo_set and p[r] > best.get(x, (-1, 0, 0))[0]: best[x] = (p[r], y, r)
        for a in todo:
            if a not in best: continue
            pr, b, r = best[a]
            why = f"probability {pr:.3f}: " + ", ".join(f"{f}={(NAME_LEVELS if f == 'name' else YESNO)[L[r, j]]}" for j, f in enumerate(fields) if L[r, j] >= 0)
            if pr >= self.prob.get("merge_p", MERGE_P) and L[r, fidx["name"]] != 3: self.union(a, b, why, jw=.80)             # a different name is never outweighed by a shared email
            elif pr >= self.prob.get("review_p", REVIEW_P): self.review.append((a, b, round(float(pr), 3), "in the review band, " + why))
        sz = self.sizes(); new = [i for i in todo if sz[i] > 1]                              # includes a partner that was also waiting and got linked
        for i in new: self.stage_of[i] = stage
        self.done = 2; self.stats.append((stage, len(todo), len(new))); return self.stats[-1]

    def explain(self, a, b):
        """The working for one pair, step by step: for the logic notes."""
        mo = self.model; fields = mo["fields"]; lv = levels(self.recs[a], self.recs[b]); rows = []; total = mo["prior"]
        for j, f in enumerate(fields):
            if f not in lv: continue
            l = lv[f]; w = math.log2(mo["m"][j][l] / mo["u"][j][l])
            if f == "name" and l == 0 and (f, 0) not in mo.get("sme", {}):
                tf = max(mo["cnt_cn"][self.recs[a]["cn"]] / mo["n"], 1e-6); w2 = math.log2(mo["m"][j][0] / tf); rows.append((f, (NAME_LEVELS if f == "name" else YESNO)[l], mo["m"][j][l], tf, w2, "term-frequency: u = how common this name is")); w = w2
            else: rows.append((f, (NAME_LEVELS if f == "name" else YESNO)[l], mo["m"][j][l], mo["u"][j][l], w, ""))
            total += w
        return rows, mo["prior"], total, 1 / (1 + 2 ** -total)

    def add_fields(self, cols, weights=None):
        """Extra columns the SME chose in Step 3 or 4: each one becomes a field that agrees or differs (weights = {column: (agree, differ)} in bits)."""
        have = {cs[0] for cs in self.custom if len(cs) == 1}
        for c in cols:
            if c in have: continue
            for i in self.ids: self.recs[i]["ck"].append(engine.ckey(self.rows[i], (c,)))
            self.custom.append((c,)); k = len(self.custom) - 1
            if weights and c in weights: self.__dict__.setdefault("colw", {})[f"custom{k}"] = dict(enumerate(weights[c]))

    def _fuzzy_why(self, x, y, a_id=None, b_id=None):             # which similarity test the two names pass, or None (the nickname table is already applied in "cn")
        why = _text_why(x["cn"], y["cn"], x["sx"], y["sx"])         # cached: the same two names are compared many times
        if why: return why
        if a_id is not None and getattr(self, "_tf", None) is not None:
            cs = float(self._tf[self._tfpos[a_id]].multiply(self._tf[self._tfpos[b_id]]).sum())
            if cs >= getattr(self, "fz", {}).get("tfidf", .85): return f"TF-IDF cosine {cs:.2f}"
        return None

    def fuzzy(self):
        """Name similarity from Jaro-Winkler, Levenshtein, token-set ratio, Soundex, TF-IDF cosine and a nickname table; a second field must agree before two records are linked."""
        recs, ids, cap = self.recs, self.ids, self.cap; todo = self.unresolved(); stage = "Fuzzy"
        withname = [i for i in ids if recs[i]["cn"]]; self._tfpos = {i: k for k, i in enumerate(withname)}; self._tf = None
        try:                                                                         # TF-IDF on 2-3 letter pieces of each name: rare pieces count for more
            from sklearn.feature_extraction.text import TfidfVectorizer
            if withname: self._tf = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 3)).fit_transform([recs[i]["cn"] for i in withname]).tocsr()
        except ImportError: pass                                                     # scikit-learn not installed: the other similarity tests still run
        dom = collections.Counter(e.split("@")[1] for i in ids for e in recs[i]["emails"])
        common = {k for k, v in dom.items() if v > cap} | FREE                   # a domain shared by more than `cap` records says nothing about the company (it is the client's own, or free mail)
        keys = lambda r: [t for t in r["cn"].split() if len(t) >= 4] + [s for s in r["sx"]]
        block = collections.defaultdict(list)
        for i in ids:
            for k in set(keys(recs[i])): block[k].append(i)
        need_second = getattr(self, "fz", {}).get("second", True)
        def second(x, y):                                                      # the cheap test first: does a field other than the name agree?
            out = []
            if x["emails"] & y["emails"]: out.append("email")
            if x["phones"] & y["phones"]: out.append("phone")
            out += [f"custom{k}" for k, (p, q) in enumerate(zip(x["ck"], y["ck"])) if p and q and p == q]
            out += [f"with{k}" for k, (p, q) in enumerate(zip(x["wk"], y["wk"])) if p and q and p == q]
            if ({e.split("@")[1] for e in x["emails"]} - common) & ({e.split("@")[1] for e in y["emails"]} - common): out.append("company domain")
            return out
        tested = set(); cnt = collections.Counter()                          # every pair is looked at once, not once from each side; cnt tells the page what happened
        for a in todo:
            x = recs[a]
            if not x["cn"]: continue
            seen, found = {a}, False
            for k in set(keys(x)):
                if len(block[k]) > cap: continue
                for b in block[k]:
                    if b in seen: continue
                    seen.add(b); y = recs[b]
                    pk = (a, b) if a < b else (b, a)
                    if pk in tested: continue
                    tested.add(pk); cnt["pairs checked"] += 1
                    other = second(x, y)
                    if other: cnt["with a second field that agrees"] += 1
                    if other or not need_second:                              # an agreeing second field: now run the (slower) name tests
                        why = self._fuzzy_why(x, y, a, b)
                        if why:
                            cnt["similar name and second field"] += 1
                            self.union(a, b, f"similar name ({why})" + (f" + {', '.join(other)}" if other else " (no second field required)"), jw=.80, alike=lambda p, q: bool(_text_why(p, q, "", "")))       # the group check must not be stricter than the name tests that just passed
                            if self.find(a) == self.find(b): found = True; break
                            cnt["blocked by the group rules"] += 1
                    elif fuzz.ratio(x["cn"], y["cn"]) >= 80:                  # no second field: only names that already look alike can reach the review list
                        why = self._fuzzy_why(x, y, a, b)
                        if why: self.review.append((a, b, 0.0, f"similar name ({why}) but no second field agrees"))
                if found: break
        self.fstats = dict(cnt)
        sz = self.sizes(); new = [i for i in todo if sz[i] > 1]
        for i in new: self.stage_of[i] = stage
        self.done = 3; self.stats.append((stage, len(todo), len(new))); return self.stats[-1]

    def cluster_ids(self):                                      # "G55" = the group whose first record is row 55 of the input file; stays the same between steps
        return {i: f"G{self.find(i) + 2}" for i in self.ids}

def to_xlsx(cols, rows, idx, extras, summary, review=None, mark=(), fill=None):
    """cols + extra columns (header, function of record id). Optional sheet of pairs to review."""
    import io
    from openpyxl import Workbook
    wb = Workbook(); ws = wb.active; ws.title = "records"; ws.append(cols + [h for h, _ in extras])
    for i in idx: ws.append([rows[i][c] for c in cols] + [f(i) for _, f in extras])
    ws.freeze_panes = "A2"
    pos = {i: k + 2 for k, i in enumerate(idx)}
    for i in mark:                                              # one example group in a pale colour; the file opens on it
        for c in ws[pos[i]]: c.fill = fill
    if mark: ws.sheet_view.topLeftCell = "A%d" % max(min(pos[i] for i in mark) - 2, 1)
    if review is not None:
        rv = wb.create_sheet("pairs to review"); rv.append(["row A", "row B", "score", "why"] + [f"A: {c}" for c in cols[:4]] + [f"B: {c}" for c in cols[:4]])
        for a, b, sc, why in review: rv.append([a + 2, b + 2, sc, why] + [rows[a][c] for c in cols[:4]] + [rows[b][c] for c in cols[:4]])
    s = wb.create_sheet("summary")
    for row in summary: s.append(list(row))
    s.column_dimensions["A"].width = 40; s.column_dimensions["B"].width = 90
    buf = io.BytesIO(); wb.save(buf); return buf.getvalue()

def pick_example(cols, rows, roles, kept, custom=(), name_with=(), cap=50, ignore_generic=True, prob=None, det=None):
    """Runs the three steps once, quietly, and returns the example people (see pick_from_funnel). Slow on big files: Step 4 does this from its own funnel instead."""
    f = Funnel(cols, rows, roles, kept, custom, name_with, cap, ignore_generic, prob, det)
    f.deterministic(); f.probabilistic(); f.fuzzy()
    return pick_from_funnel(f)

def pick_from_funnel(f):
    """Two example people (5 records each), picked from a funnel whose three steps have run: the one linked in the most steps, plus another preferring a Fuzzy link.
    Returns their row numbers (0-based) or [] if none."""
    sz, groups = f.sizes(), collections.defaultdict(list)
    for i in f.ids:
        if sz[i] > 1: groups[f.find(i)].append(i)
    def stages_of(x): c = collections.Counter(f.stage_of.get(i) for i in x); return sum(1 for s in ("Deterministic", "Probabilistic", "Fuzzy") if c[s])
    glist = list(groups.values())
    if not glist: return []
    fz = lambda x: any(f.stage_of.get(i) == "Fuzzy" for i in x)
    key = lambda x: (abs(len(x) - 5), -stages_of(x), min(x))                 # 5 records first, then linked in the most steps
    first = min(glist, key=key)                                               # person 1: 5 records, linked in the most steps
    rest = [x for x in glist if x is not first]
    second = min(rest, key=lambda x: (not fz(x),) + key(x)) if rest else []   # person 2: another 5 records, preferring one with a Fuzzy link
    return sorted(set(first) | set(second))
