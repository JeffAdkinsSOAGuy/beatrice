#!/usr/bin/env python3
"""Compare two drafts of the screenplay and report what changed.

    python Tools/script_compare/fountain_compare.py 33 33d
    python Tools/script_compare/fountain_compare.py Beatrice_32d.fountain Script/drafts/Beatrice_33d.fountain
    python Tools/script_compare/fountain_compare.py 33 33d --open      # open the report in a browser
    python Tools/script_compare/fountain_compare.py --list             # the drafts in Script/drafts

A short name such as "33d" means Script/drafts/Beatrice_33d.fountain.

Scenes are matched by content (heading and text), not by position, so a scene that was
renamed or moved is still recognised. The report covers:
  - totals: scenes, words, speeches, and lines per character, old against new
  - a scene map: every scene with its old and new position and what happened to it
  - the edits inside each changed scene, with changed words highlighted

The HTML report goes to Proposed/reports/ (local only, not committed).
Written for the Celtx .fountain export: '.' headings, '!' action, '>' transitions,
cues indented 10 or more spaces, parentheticals in brackets, dialogue indented.
"""

import argparse
import difflib
import html
import re
import sys
import webbrowser
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DRAFTS = REPO / "Script" / "drafts"
REPORTS = REPO / "Proposed" / "reports"

MATCH_MIN = 0.30   # below this, two scenes are not the same scene
MOVED_MIN = 0.45   # an out-of-order pair at least this similar is a moved scene

CUE = re.compile(r"^[A-Z0-9][A-Z0-9 .'&#\-]*(\s*\([^)]*\))*\s*(\^)?$")
EXT = re.compile(r"\s*\((V\.O\.|O\.S\.|O\.C\.|CONT'D|CONT’D|CONT\.D|PRE-LAP|FILTERED)\)", re.I)


# ------------------------------------------------------------------ parsing

class Element:
    __slots__ = ("kind", "who", "text")

    def __init__(self, kind, text, who=""):
        self.kind, self.text, self.who = kind, text, who

    def key(self):
        return f"{self.kind}|{self.who}|{self.text}"

    def label(self):
        return {"action": "Action", "speech": self.who, "transition": "Transition"}[self.kind]


class Scene:
    def __init__(self, heading, index):
        self.heading, self.index, self.elements = heading, index, []

    def words(self):
        return sum(len(e.text.split()) for e in self.elements)

    def body(self):
        return " ".join(e.text for e in self.elements)


class Draft:
    def __init__(self, path):
        self.path = Path(path)
        self.name = self.path.stem
        self.title = {}
        self.scenes = []
        self._parse(self.path.read_text(encoding="utf-8-sig").replace("\r\n", "\n"))

    def _parse(self, text):
        lines = text.split("\n")
        i = 0
        if lines and re.match(r"^[A-Za-z][A-Za-z ]*:", lines[0]):
            key = None
            while i < len(lines) and lines[i].strip():
                m = re.match(r"^([A-Za-z][A-Za-z ]*):\s*(.*)$", lines[i])
                if m:
                    key = m.group(1)
                    self.title[key] = m.group(2).strip()
                elif key:
                    self.title[key] = (self.title[key] + " " + lines[i].strip()).strip()
                i += 1
        scene = Scene("(before the first scene)", 0)
        speech = None  # the speech being built: [who, [parts]]

        def end_speech():
            nonlocal speech
            if speech and speech[1]:
                scene.elements.append(Element("speech", " ".join(speech[1]), speech[0]))
            speech = None

        for raw in lines[i:]:
            s = raw.strip()
            indent = len(raw) - len(raw.lstrip(" "))
            if not s:
                continue
            if s.startswith(".") and not s.startswith(".."):
                end_speech()
                if scene.elements or scene.index:
                    self.scenes.append(scene)
                scene = Scene(s[1:].strip(), len(self.scenes) + 1)
                continue
            if s.startswith(">"):
                end_speech()
                t = s.lstrip(">").rstrip("<").lstrip("!").strip()
                scene.elements.append(Element("transition", t))
                continue
            if s.startswith("!"):
                end_speech()
                scene.elements.append(Element("action", s[1:].strip()))
                continue
            if s.startswith("@") or (indent >= 10 and CUE.match(s)):
                end_speech()
                who = EXT.sub("", s.lstrip("@").rstrip("^").strip()).strip()
                speech = [who, []]
                continue
            if speech is not None and indent >= 2:
                speech[1].append(s)
                continue
            end_speech()
            scene.elements.append(Element("action", s))
        end_speech()
        if scene.elements or scene.index:
            self.scenes.append(scene)
        for n, sc in enumerate(self.scenes):
            sc.index = n if self.scenes[0].index == 0 else n + 1

    def numbered(self):
        return [s for s in self.scenes if s.index]

    def stats(self):
        speeches, words = Counter(), Counter()
        for sc in self.scenes:
            for e in sc.elements:
                if e.kind == "speech":
                    speeches[e.who] += 1
                    words[e.who] += len(e.text.split())
        return speeches, words


# ------------------------------------------------------------------ matching

def shingles(text, n=3):
    w = re.findall(r"[a-z0-9']+", text.lower())
    return {" ".join(w[i:i + n]) for i in range(max(1, len(w) - n + 1))} if w else set()


def similarity(a, b, cache):
    ka, kb = id(a), id(b)
    if ka not in cache:
        cache[ka] = shingles(a.body())
    if kb not in cache:
        cache[kb] = shingles(b.body())
    sa, sb = cache[ka], cache[kb]
    body = len(sa & sb) / len(sa | sb) if (sa or sb) else 1.0
    head = difflib.SequenceMatcher(None, a.heading.lower(), b.heading.lower()).ratio()
    if not sa and not sb:
        return head
    return 0.25 * head + 0.75 * body


def match_scenes(old, new):
    """Order-preserving best alignment, then moved scenes among the leftovers."""
    cache = {}
    sim = [[similarity(a, b, cache) for b in new] for a in old]
    n, m = len(old), len(new)
    best = [[0.0] * (m + 1) for _ in range(n + 1)]
    move = [[None] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            opts = [(best[i + 1][j], "skip_old"), (best[i][j + 1], "skip_new")]
            if sim[i][j] >= MATCH_MIN:
                opts.append((best[i + 1][j + 1] + sim[i][j], "match"))
            best[i][j], move[i][j] = max(opts, key=lambda o: o[0])
    pairs, i, j = [], 0, 0
    while i < n and j < m:
        mv = move[i][j]
        if mv == "match":
            pairs.append((i, j, sim[i][j], "in order"))
            i, j = i + 1, j + 1
        elif mv == "skip_old":
            i += 1
        else:
            j += 1
    used_old = {p[0] for p in pairs}
    used_new = {p[1] for p in pairs}
    cands = sorted(((sim[a][b], a, b) for a in range(n) if a not in used_old
                    for b in range(m) if b not in used_new if sim[a][b] >= MOVED_MIN), reverse=True)
    for s, a, b in cands:
        if a in used_old or b in used_new:
            continue
        pairs.append((a, b, s, "moved"))
        used_old.add(a)
        used_new.add(b)
    return pairs, [a for a in range(n) if a not in used_old], [b for b in range(m) if b not in used_new]


# ------------------------------------------------------------------ element diff

def word_diff(a, b):
    """Return (old_html, new_html) with changed words marked."""
    wa, wb = a.split(" "), b.split(" ")
    sm = difflib.SequenceMatcher(None, wa, wb, autojunk=False)
    oa, ob = [], []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        x, y = html.escape(" ".join(wa[i1:i2])), html.escape(" ".join(wb[j1:j2]))
        if tag == "equal":
            oa.append(x)
            ob.append(y)
        else:
            if x:
                oa.append(f"<del>{x}</del>")
            if y:
                ob.append(f"<ins>{y}</ins>")
    return " ".join(oa), " ".join(ob)


def diff_elements(old_sc, new_sc):
    """List of (op, old_el, new_el): op is same, changed, added, cut."""
    a, b = old_sc.elements, new_sc.elements
    sm = difflib.SequenceMatcher(None, [e.key() for e in a], [e.key() for e in b], autojunk=False)
    out = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            out += [("same", a[i], b[j]) for i, j in zip(range(i1, i2), range(j1, j2))]
            continue
        olds, news = list(range(i1, i2)), list(range(j1, j2))
        # pair up edited elements of the same kind and speaker, in order
        jn = 0
        for i in olds:
            hit = None
            for k in range(jn, len(news)):
                e, f = a[i], b[news[k]]
                if e.kind == f.kind and e.who == f.who and \
                        difflib.SequenceMatcher(None, e.text, f.text).quick_ratio() > 0.4:
                    hit = k
                    break
            if hit is None:
                out.append(("cut", a[i], None))
                continue
            for k in range(jn, hit):
                out.append(("added", None, b[news[k]]))
            out.append(("changed", a[i], b[news[hit]]))
            jn = hit + 1
        for k in range(jn, len(news)):
            out.append(("added", None, b[news[k]]))
    return out


# ------------------------------------------------------------------ report

CSS = """
:root{--bg:#fbfaf7;--fg:#222;--muted:#777;--line:#e4e0d8;--card:#fff;--ins:#d9f2dd;--insfg:#14532d;
--del:#fbdada;--delfg:#7f1d1d;--chg:#fff4d6;--accent:#6a5fd0}
@media (prefers-color-scheme:dark){:root{--bg:#1b1b1d;--fg:#e8e6e1;--muted:#9a978f;--line:#34333a;
--card:#232327;--ins:#1f3d27;--insfg:#bff0c8;--del:#4a2222;--delfg:#ffd0d0;--chg:#3b3420;--accent:#a99cff}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);
font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:1100px;margin:0 auto;padding:24px 16px 80px}
h1{font-size:22px;margin:0 0 4px}h2{font-size:17px;margin:32px 0 8px;border-bottom:1px solid var(--line);padding-bottom:4px}
.muted{color:var(--muted)}table{border-collapse:collapse;width:100%;font-size:14px}
th,td{text-align:left;padding:4px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-weight:600}td.n{text-align:right;font-variant-numeric:tabular-nums}
.pill{display:inline-block;padding:0 8px;border-radius:10px;font-size:12px;white-space:nowrap}
.s-same{background:transparent;color:var(--muted)}.s-changed{background:var(--chg)}
.s-added{background:var(--ins);color:var(--insfg)}.s-cut{background:var(--del);color:var(--delfg)}
.s-moved{background:var(--accent);color:#fff}
.tiles{display:flex;flex-wrap:wrap;gap:10px;margin:12px 0}
.tile{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:8px 14px;min-width:130px}
.tile b{display:block;font-size:20px}
details{background:var(--card);border:1px solid var(--line);border-radius:8px;margin:8px 0;padding:0 12px}
summary{cursor:pointer;padding:8px 0;font-weight:600}
.el{padding:6px 0;border-top:1px solid var(--line)}.who{font-weight:600;font-size:13px;color:var(--muted)}
.added .txt{background:var(--ins);color:var(--insfg)}.cut .txt{background:var(--del);color:var(--delfg);text-decoration:line-through}
ins{background:var(--ins);color:var(--insfg);text-decoration:none}del{background:var(--del);color:var(--delfg)}
.two{display:grid;grid-template-columns:1fr 1fr;gap:12px}@media (max-width:700px){.two{grid-template-columns:1fr}}
.lbl{font-size:12px;color:var(--muted)}a{color:var(--accent)}
.d{font-variant-numeric:tabular-nums}.up{color:#15803d}.down{color:#b91c1c}
"""


def signed(n):
    return f"+{n}" if n > 0 else str(n)


def delta_html(n):
    cls = "up" if n > 0 else "down" if n < 0 else "muted"
    return f'<span class="d {cls}">{signed(n) if n else "–"}</span>'


def build(old, new):
    os_, ns = old.numbered(), new.numbered()
    pairs, cut, added = match_scenes(os_, ns)
    rows = []  # (sort_key, dict)
    changed_scenes = []
    for a, b, s, how in pairs:
        A, B = os_[a], ns[b]
        diffs = diff_elements(A, B)
        edits = [d for d in diffs if d[0] != "same"]
        status = "moved" if how == "moved" else ("changed" if edits or A.heading != B.heading else "same")
        r = dict(old=A, new=B, status=status, diffs=diffs, edits=edits, sim=s)
        rows.append(((B.index, 0), r))
        if status != "same":
            changed_scenes.append(r)
    for a in cut:
        rows.append(((_new_pos_for_cut(a, pairs), 1), dict(old=os_[a], new=None, status="cut")))
    for b in added:
        rows.append(((ns[b].index, 0), dict(old=None, new=ns[b], status="added")))
    rows = [r for _, r in sorted(rows, key=lambda x: x[0])]
    return rows, changed_scenes


def _new_pos_for_cut(a, pairs):
    """Place a cut scene just after where its old neighbour landed."""
    before = [p for p in pairs if p[0] < a]
    return (max(before, key=lambda p: p[0])[1] + 1 + 0.5) if before else 0.5


def render(old, new, rows, changed):
    so, sw = old.stats()
    no, nw = new.stats()
    ow = sum(s.words() for s in old.scenes)
    nwt = sum(s.words() for s in new.scenes)
    count = Counter(r["status"] for r in rows)
    out = [f"<!doctype html><html lang='en'><head><meta charset='utf-8'>"
           f"<meta name='viewport' content='width=device-width,initial-scale=1'>"
           f"<title>{html.escape(old.name)} vs {html.escape(new.name)}</title><style>{CSS}</style></head><body><main>"]
    out.append(f"<h1>{html.escape(old.name)} → {html.escape(new.name)}</h1>")
    dd = [f"{html.escape(d.title.get('Draft date', ''))}" for d in (old, new)]
    if any(dd):
        out.append(f"<div class='muted'>Draft dates: {dd[0] or '?'} → {dd[1] or '?'}</div>")
    out.append("<div class='tiles'>")
    for label, a, b in (("Scenes", len(old.numbered()), len(new.numbered())), ("Words", ow, nwt),
                        ("Speeches", sum(so.values()), sum(no.values()))):
        out.append(f"<div class='tile'><span class='muted'>{label}</span><b>{b:,}</b>{delta_html(b - a)} from {a:,}</div>")
    out.append("</div><div class='tiles'>")
    for st in ("changed", "moved", "added", "cut", "same"):
        out.append(f"<div class='tile'><span class='pill s-{st}'>{st}</span><b>{count.get(st, 0)}</b>scenes</div>")
    out.append("</div>")

    # characters
    names = sorted(set(so) | set(no), key=lambda k: -(no.get(k, 0) + so.get(k, 0)))
    out.append("<h2>Characters</h2><table><tr><th>Character</th><th class='n'>Speeches</th><th class='n'>Δ</th>"
               "<th class='n'>Words</th><th class='n'>Δ</th><th></th></tr>")
    for k in names:
        note = "<span class='pill s-added'>new</span>" if k not in so else \
               "<span class='pill s-cut'>gone</span>" if k not in no else ""
        out.append(f"<tr><td>{html.escape(k)}</td><td class='n'>{no.get(k, 0)}</td><td class='n'>{delta_html(no.get(k, 0) - so.get(k, 0))}</td>"
                   f"<td class='n'>{nw.get(k, 0):,}</td><td class='n'>{delta_html(nw.get(k, 0) - sw.get(k, 0))}</td><td>{note}</td></tr>")
    out.append("</table>")

    # scene map
    out.append("<h2>Scene map</h2><table><tr><th class='n'>Old</th><th class='n'>New</th><th>Scene</th>"
               "<th>What happened</th><th class='n'>Words Δ</th></tr>")
    for r in rows:
        A, B = r["old"], r["new"]
        head = html.escape((B or A).heading)
        if A and B and A.heading != B.heading:
            head = word_diff(A.heading, B.heading)[1] + f"<div class='muted'>was: {html.escape(A.heading)}</div>"
        link = f"<a href='#s{B.index}'>{head}</a>" if B and r["status"] != "same" else head
        wd = (B.words() if B else 0) - (A.words() if A else 0)
        extra = ""
        if r["status"] in ("changed", "moved"):
            c = Counter(d[0] for d in r["edits"])
            extra = " <span class='muted'>" + ", ".join(f"{v} {k}" for k, v in c.items()) + "</span>" if c else ""
        out.append(f"<tr><td class='n'>{A.index if A else ''}</td><td class='n'>{B.index if B else ''}</td>"
                   f"<td>{link}</td><td><span class='pill s-{r['status']}'>{r['status']}</span>{extra}</td>"
                   f"<td class='n'>{delta_html(wd)}</td></tr>")
    out.append("</table>")

    # scene detail
    out.append("<h2>Changes, scene by scene</h2>")
    for r in rows:
        A, B, st = r["old"], r["new"], r["status"]
        if st == "same":
            continue
        sc = B or A
        tag = f"new {B.index}" if B else f"old {A.index}"
        out.append(f"<details open id='s{B.index if B else 'cut' + str(A.index)}'><summary>"
                   f"<span class='pill s-{st}'>{st}</span> {tag} · {html.escape(sc.heading)}"
                   + (f" <span class='muted'>(was old {A.index})</span>" if A and B and A.index != B.index else "")
                   + "</summary>")
        if st in ("added", "cut"):
            cls = "added" if st == "added" else "cut"
            for e in sc.elements:
                out.append(f"<div class='el {cls}'><div class='who'>{html.escape(e.label())}</div>"
                           f"<div class='txt'>{html.escape(e.text)}</div></div>")
        else:
            if A.heading != B.heading:
                h1, h2 = word_diff(A.heading, B.heading)
                out.append(f"<div class='el'><div class='who'>Heading</div><div class='two'><div>{h1}</div><div>{h2}</div></div></div>")
            for op, e, f in r["edits"]:
                if op == "changed":
                    x, y = word_diff(e.text, f.text)
                    out.append(f"<div class='el'><div class='who'>{html.escape(f.label())} · changed</div>"
                               f"<div class='two'><div><div class='lbl'>{html.escape(old.name)}</div>{x}</div>"
                               f"<div><div class='lbl'>{html.escape(new.name)}</div>{y}</div></div></div>")
                elif op == "added":
                    out.append(f"<div class='el added'><div class='who'>{html.escape(f.label())} · added</div>"
                               f"<div class='txt'>{html.escape(f.text)}</div></div>")
                elif op == "cut":
                    out.append(f"<div class='el cut'><div class='who'>{html.escape(e.label())} · cut</div>"
                               f"<div class='txt'>{html.escape(e.text)}</div></div>")
            if not r["edits"] and st == "moved":
                out.append("<div class='el muted'>Text unchanged; only its position moved.</div>")
        out.append("</details>")
    out.append("</main></body></html>")
    return "\n".join(out)


def summary(old, new, rows):
    so, _ = old.stats()
    no, _ = new.stats()
    c = Counter(r["status"] for r in rows)
    lines = [f"{old.name} -> {new.name}",
             f"  scenes {len(old.numbered())} -> {len(new.numbered())}:  "
             + ", ".join(f"{c.get(k, 0)} {k}" for k in ("changed", "moved", "added", "cut", "same"))]
    newc = sorted(set(no) - set(so))
    gone = sorted(set(so) - set(no))
    if newc:
        lines.append("  new characters: " + ", ".join(newc))
    if gone:
        lines.append("  characters gone: " + ", ".join(gone))
    for r in rows:
        if r["status"] == "same":
            continue
        A, B = r["old"], r["new"]
        pos = f"{A.index if A else '-':>3} -> {B.index if B else '-':<3}"
        lines.append(f"  {pos} {r['status']:8} {(B or A).heading}")
    return "\n".join(lines)


# ------------------------------------------------------------------ cli

def resolve(arg):
    p = Path(arg)
    if p.exists():
        return p
    for cand in (DRAFTS / arg, DRAFTS / f"{arg}.fountain", DRAFTS / f"Beatrice_{arg}.fountain"):
        if cand.exists():
            return cand
    sys.exit(f"Can't find draft '{arg}'. Use --list to see the drafts in {DRAFTS}.")


def main():
    ap = argparse.ArgumentParser(description="Compare two .fountain drafts.")
    ap.add_argument("old", nargs="?", help="older draft: a path or a short name like 33")
    ap.add_argument("new", nargs="?", help="newer draft: a path or a short name like 33d")
    ap.add_argument("--out", help="report path (default Proposed/reports/<old>_vs_<new>.html)")
    ap.add_argument("--open", action="store_true", help="open the report in a browser")
    ap.add_argument("--list", action="store_true", help="list drafts in Script/drafts")
    a = ap.parse_args()
    if a.list or not (a.old and a.new):
        for p in sorted(DRAFTS.glob("*.fountain"), key=lambda p: [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", p.stem)]):
            print(p.stem)
        return
    old, new = Draft(resolve(a.old)), Draft(resolve(a.new))
    rows, changed = build(old, new)
    out = Path(a.out) if a.out else REPORTS / f"{old.name}_vs_{new.name}.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(old, new, rows, changed), encoding="utf-8")
    print(summary(old, new, rows))
    print(f"\nReport: {out}")
    if a.open:
        webbrowser.open(out.resolve().as_uri())


if __name__ == "__main__":
    main()
