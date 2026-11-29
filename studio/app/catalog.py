"""Catalog items and where they appear.

An item's scenes come from two places:
  - explicit links: the item's own `scenes` list (scene registry ids), set in the Studio;
  - blocking: a beat-book scene's `uses` list, for scenes that are blocked (linked to the
    registry through the scene's `beatbook` field).
"""

import re

from . import repo, scenes

# Fields the Studio may change on an item. Everything else (ids, looks results, beats) is
# left alone.
EDITABLE = {
    "name", "description", "status", "build",
    "look.prompt", "look.faces", "look.figure", "look.default_costume",
    "look.costume", "look.era", "look.wearer", "look.variants", "look.moment",
}


def _usage(bb: dict, reg: dict) -> dict:
    """item id -> set of scene ids, from blocked scenes' `uses`."""
    to_reg = {s.get("beatbook"): s["id"] for s in reg["scenes"] if s.get("beatbook")}
    out: dict = {}
    for b in bb.get("scenes", []):
        sid = to_reg.get(b["id"])
        if not sid:
            continue
        for u in b.get("uses", []):
            out.setdefault(u, set()).add(sid)
    return out


def _norm(s: str) -> str:
    s = re.sub(r"\(.*?\)", "", s.upper())
    return " ".join(re.findall(r"[A-Z0-9]+", s))


def _speaking(bb: dict, reg: dict) -> dict:
    """character id -> scenes where that character speaks, matching names to script cues:
    exact ('Young Beatrice (1883)' = YOUNG BEATRICE, 'Mrs Rogers' = MRS. ROGERS), otherwise the
    first name ('Beatrice McScrooge' = BEATRICE) when no other character claims that cue."""
    chars = [e for e in bb["catalog"] if e.get("category") in ("character", "extra")]
    cues = {_norm(sp) for s in reg["scenes"] for sp in s["speakers"]}
    exact = {_norm(e["name"]): e["id"] for e in chars}
    cue_to_id = {}
    for cue in cues:
        if cue in exact:
            cue_to_id[cue] = exact[cue]
            continue
        firsts = [e["id"] for e in chars if _norm(e["name"]).split(" ")[:1] == [cue]]
        if len(firsts) == 1:
            cue_to_id[cue] = firsts[0]
    out: dict = {}
    for s in reg["scenes"]:
        for sp in s["speakers"]:
            cid = cue_to_id.get(_norm(sp))
            if cid:
                out.setdefault(cid, set()).add(s["id"])
    return out


def items() -> list[dict]:
    bb, reg = repo.load_beatbook(), scenes.load() or {"scenes": []}
    used = _usage(bb, reg)
    for cid, sids in _speaking(bb, reg).items():
        used.setdefault(cid, set()).update(sids)
    order = {s["id"]: s["number"] for s in reg["scenes"]}
    out = []
    for e in bb["catalog"]:
        linked = set(e.get("scenes", [])) | used.get(e["id"], set())
        out.append({"id": e["id"], "category": e.get("category", ""), "name": e.get("name", ""),
                    "status": e.get("status", ""), "description": e.get("description", ""),
                    "scenes": sorted(linked, key=lambda s: order.get(s, 999)),
                    "has_look": bool((e.get("look") or {}).get("prompt") or (e.get("looks") or {}).get("face"))})
    return out


def item(item_id: str) -> dict:
    bb = repo.load_beatbook()
    e = next((x for x in bb["catalog"] if x["id"] == item_id), None)
    if not e:
        raise KeyError(item_id)
    summary = next(i for i in items() if i["id"] == item_id)
    return {**e, "scenes_linked": summary["scenes"]}


def scene_items(scene_id: str) -> list[dict]:
    return [i for i in items() if scene_id in i["scenes"]]


def categories() -> list[str]:
    return sorted({e.get("category", "") for e in repo.load_beatbook()["catalog"]} - {""})
