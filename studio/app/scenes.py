"""Scene registry: every scene gets a stable id that survives redrafts.

Script/scenes.json holds the current draft's scenes in order, each with its id, plus scenes cut
in earlier drafts and a history of what each new draft changed. When a new draft arrives, the
compare tool's content matching carries ids forward; new scenes get new ids, cut scenes move to
`cut`. Nothing changes until Jeff confirms the preview.
"""

import json
import re
from datetime import date

from . import repo

TIME_WORDS = {
    "MORNING", "NIGHT", "DAY", "EVENING", "DUSK", "DAWN", "AFTERNOON", "LATER", "CONTINUOUS",
    "SAME", "TIME", "MOMENTS", "THAT", "LATE", "EARLY", "CHRISTMAS", "A", "YEAR", "TIME-LAPSE",
}


# Fields set by hand (or accepted from Ask) on a scene, carried forward to new drafts.
KEPT_FIELDS = ("day", "era")


def days() -> list[dict]:
    """Story days in story order: [{id, name, when, note}]."""
    return (load() or {}).get("days", [])


def _registry_path():
    return repo.require_repo() / "Script" / "scenes.json"


def load() -> dict | None:
    p = _registry_path()
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def save(reg: dict) -> None:
    _registry_path().write_text(json.dumps(reg, indent=2, ensure_ascii=False) + "\n",
                                encoding="utf-8", newline="\n")


def slug(heading: str) -> str:
    """'INT. BEATRICE STORE - STUDIO - MORNING' -> 'beatrice_store_studio'."""
    h = re.sub(r"^(INT\./EXT\.|INT/EXT|I/E|INT\.|EXT\.)\s*", "", heading.upper())
    h = re.sub(r"\(.*?\)", "", h).replace("'", "").replace("’", "")
    parts = [p.strip() for p in h.split(" - ")]
    keep = []
    for p in parts:
        words = re.findall(r"[A-Z0-9]+", p)
        if words and all(w in TIME_WORDS or w.isdigit() for w in words):
            continue
        keep.append(p)
    text = " ".join(keep) or h
    text = re.sub(r"\(.*?\)", "", text)
    s = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return s[:48] or "scene"


def _speakers(scene) -> list[str]:
    seen = []
    for e in scene.elements:
        if e.kind == "speech" and e.who not in seen:
            seen.append(e.who)
    return seen


def _entry(scene, sid) -> dict:
    return {"id": sid, "number": scene.index, "heading": scene.heading,
            "speakers": _speakers(scene), "words": scene.words()}


def _unique(base: str, taken: set) -> str:
    sid, n = f"sc.{base}", 2
    while sid in taken:
        sid, n = f"sc.{base}_{n}", n + 1
    taken.add(sid)
    return sid


def _all_ids(reg: dict) -> set:
    return {s["id"] for s in reg.get("scenes", [])} | {s["id"] for s in reg.get("cut", [])}


def _draft(name: str):
    fc = repo.compare_module()
    return fc.Draft(fc.resolve(name) if not str(name).endswith(".fountain") else name)


def initialise(draft_name: str) -> dict:
    """First registry, from one draft. Refuses if one already exists."""
    if load():
        raise ValueError("A scene registry already exists; use a new draft to advance it.")
    d = _draft(draft_name)
    taken: set = set()
    scenes = [_entry(s, _unique(slug(s.heading), taken)) for s in d.numbered()]
    reg = {"draft": d.name, "scenes": scenes, "cut": [],
           "history": [{"draft": d.name, "date": date.today().isoformat(), "note": "registry started",
                        "added": [s["id"] for s in scenes], "cut": [], "moved": []}]}
    _link_beatbook(reg)
    return reg


def preview_advance(new_draft: str) -> dict:
    """What would change if the registry moved to `new_draft`. Writes nothing."""
    reg = load()
    if not reg:
        raise ValueError("No scene registry yet.")
    fc = repo.compare_module()
    old, new = _draft(reg["draft"]), _draft(new_draft)
    os_, ns = old.numbered(), new.numbered()
    pairs, cut, added = fc.match_scenes(os_, ns)
    by_old_number = {s["number"]: s["id"] for s in reg["scenes"]}
    taken = _all_ids(reg)
    new_ids = {}
    moved = []
    for a, b, sim, how in pairs:
        sid = by_old_number.get(os_[a].index)
        if sid:
            new_ids[b] = sid
            if how == "moved":
                moved.append(sid)
    added_ids = []
    for b in added:
        new_ids[b] = _unique(slug(ns[b].heading), taken)
        added_ids.append(new_ids[b])
    # Matched scenes keep what Jeff has set on them (story day, era) across drafts.
    old_by_id = {s["id"]: s for s in reg["scenes"]}
    scenes = []
    for i, s in enumerate(ns):
        entry = _entry(s, new_ids[i])
        for k in KEPT_FIELDS:
            if k in old_by_id.get(new_ids[i], {}):
                entry[k] = old_by_id[new_ids[i]][k]
        scenes.append(entry)
    cut_entries = [{"id": by_old_number.get(os_[a].index), "heading": os_[a].heading,
                    "last_draft": reg["draft"]} for a in cut if by_old_number.get(os_[a].index)]
    return {"from": reg["draft"], "to": new.name, "scenes": scenes, "added": added_ids,
            "cut": cut_entries, "moved": moved}


def apply_advance(new_draft: str) -> dict:
    reg = load()
    pv = preview_advance(new_draft)
    reg["draft"] = pv["to"]
    reg["scenes"] = pv["scenes"]
    reg["cut"] = reg.get("cut", []) + pv["cut"]
    reg.setdefault("history", []).append({
        "draft": pv["to"], "date": date.today().isoformat(), "added": pv["added"],
        "cut": [c["id"] for c in pv["cut"]], "moved": pv["moved"]})
    _link_beatbook(reg)
    save(reg)
    return pv


def _link_beatbook(reg: dict) -> None:
    """Note which registry scene each blocked beat-book scene is (by heading similarity)."""
    import difflib
    try:
        bb = repo.load_beatbook()
    except Exception:
        return
    for s in reg["scenes"]:
        s.pop("beatbook", None)
    for b in bb.get("scenes", []):
        best, score = None, 0.0
        for s in reg["scenes"]:
            r = difflib.SequenceMatcher(None, b.get("slug", "").upper(), s["heading"].upper()).ratio()
            if r > score:
                best, score = s, r
        if best and score >= 0.8 and "beatbook" not in best:
            best["beatbook"] = b["id"]


def scene_text(scene_id: str) -> dict:
    """The scene's elements from the current draft, for display and for the model."""
    reg = load()
    entry = next((s for s in reg["scenes"] if s["id"] == scene_id), None)
    if not entry:
        raise KeyError(scene_id)
    d = _draft(reg["draft"])
    sc = next(s for s in d.numbered() if s.index == entry["number"])
    return {**entry, "elements": [{"kind": e.kind, "who": e.who, "text": e.text} for e in sc.elements]}
