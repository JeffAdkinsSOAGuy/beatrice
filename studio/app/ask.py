"""Ask: plain-English requests become proposed change sets that Jeff accepts or rejects.

The model gets only what's relevant (the scene's text, the item, the catalog index, the rules)
and must answer in a fixed JSON shape. Every change is validated before it is shown; nothing is
written until changes are accepted.
"""

import json
import uuid
from datetime import datetime, timezone

import anthropic

from . import catalog, repo, scenes, services

RULES = """You are the production assistant inside Beatrice Studio, the working tool for the film
"Beatrice" (working title "The Instigators: Beatrice"), written and directed by Jeff Adkins.

The film: London, Edwardian era (late 1907 to Christmas Eve 1908, with flashbacks to 1843, 1883
and 1887, and the ghosts' trips to the 1920s, 50s and 80s). Beatrice McScrooge, a court
dressmaker who signs her name on other women's designs, is visited by three ghosts of Fashion
(Patsy, Percella, Felicity) with porcelain faces and green glass eyes. A Christmas Carol
inversion about credit and authorship.

How you work:
- You PROPOSE changes to the production catalog; Jeff decides. Make only the changes the request
  asks for, each small and specific, each with a one-line reason.
- Ground everything in the script text you are given. Never invent story facts the script
  doesn't support; if the script is silent, say so in the summary rather than guessing.
- Use British spelling (colour, grey, centre, programme). Period-accurate detail.
- Reuse existing catalog items; check the catalog index before adding anything. New item ids
  follow the existing pattern: char.<name>, ward.<what>, prop.<what>, set.<place>,
  piece.<what>, dress.<what>, fx.<what>, light.<what>.
- Link items to scenes with scene registry ids (sc....), never with scene numbers.
- Images: for characters, look.prompt is the headshot prompt with [FACE] where each look.faces line
  goes. For every other item, look.prompt is its concept-image prompt (a set's establishing view, a
  gown on a dress form, a prop reference); put [VARIANT] where each look.variants line goes, or leave
  look.prompt empty to use one built from the description. Keep prompts photographic and period-accurate.
- If the request is a question rather than a change, answer it in the summary and propose no
  changes.

Operations:
- set_field: change one field of an existing item. `field` is one of: {fields}. For look.faces and look.variants
  give one line per line of `value` (look.variants are variation lines for an item's concept images); for look.wearer give character ids separated by commas.
- add_item: a new item. `item` is the new id, `category` one of: {categories}; `name` and
  `value` (its description) required.
- link_scene / unlink_scene: `item` and `scene` (a registry id).
- set_scene: change a scene in the registry. `scene` is its id, `field` is "day" (a story day id)
  or "era" (free text, for scenes set in another period, e.g. "1920s"); `value` the new value.
  `item` repeats the scene id.
- add_story_day: a new story day. `item` is its id (day.<short_name>), `name` its label,
  `value` when it is (e.g. "Spring 1909"). Story days are the units of costume continuity:
  everyone keeps the same clothes within a story day unless the script says they change.
Unused fields are null."""

CHANGE_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "changes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "op": {"type": "string", "enum": ["set_field", "add_item", "link_scene", "unlink_scene",
                                                      "set_scene", "add_story_day"]},
                    "item": {"type": "string"},
                    "field": {"type": ["string", "null"]},
                    "category": {"type": ["string", "null"]},
                    "name": {"type": ["string", "null"]},
                    "value": {"type": ["string", "null"]},
                    "scene": {"type": ["string", "null"]},
                    "reason": {"type": "string"},
                },
                "required": ["op", "item", "field", "category", "name", "value", "scene", "reason"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["summary", "changes"],
    "additionalProperties": False,
}

def _prop_path(pid: str):
    d = repo.state_dir() / "proposals"
    d.mkdir(exist_ok=True)
    if not pid.isalnum():
        raise KeyError("Bad proposal id.")
    return d / f"{pid}.json"


def save_proposal(p: dict) -> None:
    """On disk, not in memory: the app runs several workers, and Apply may reach another one."""
    _prop_path(p["id"]).write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")


def load_proposal(pid: str) -> dict:
    path = _prop_path(pid)
    if not path.exists():
        raise KeyError("That proposal has expired. Ask again.")
    return json.loads(path.read_text(encoding="utf-8"))


def _scene_block(scene_id: str, limit_words: int = 6000) -> str:
    t = scenes.scene_text(scene_id)
    lines, words = [], 0
    for e in t["elements"]:
        line = f"{e['who']}: {e['text']}" if e["kind"] == "speech" else f"[{e['kind']}] {e['text']}"
        words += len(line.split())
        if words > limit_words:
            lines.append("[... scene continues ...]")
            break
        lines.append(line)
    return f"SCENE {t['number']} ({t['id']}): {t['heading']}\n" + "\n".join(lines)


def _context(scope: dict) -> str:
    reg = scenes.load()
    idx = "\n".join(f"{i['id']} | {i['category']} | {i['name']} | scenes: {', '.join(i['scenes']) or '-'}"
                    for i in catalog.items())
    scene_list = "\n".join(f"{s['number']}. {s['id']}: {s['heading']}"
                           + (f" [day: {s['day']}]" if s.get("day") else "")
                           + (f" [era: {s['era']}]" if s.get("era") else "") for s in reg["scenes"])
    day_list = "\n".join(f"{d['id']}: {d['name']} ({d.get('when', '')})" + (f" - {d['note']}" if d.get("note") else "")
                         for d in reg.get("days", [])) or "(none yet)"
    parts = [f"CURRENT DRAFT: {reg['draft']}", f"STORY DAYS (in story order):\n{day_list}",
             f"SCENE REGISTRY:\n{scene_list}", f"CATALOG INDEX:\n{idx}"]
    if scope.get("scene"):
        parts.append(_scene_block(scope["scene"]))
    if scope.get("item"):
        it = catalog.item(scope["item"])
        shown = {k: v for k, v in it.items() if k not in ("looks",)}
        parts.append("ITEM:\n" + json.dumps(shown, ensure_ascii=False, indent=1))
        for sid in it["scenes_linked"][:3]:
            parts.append(_scene_block(sid, limit_words=2500))
    return "\n\n".join(parts)


def _validate(ch: dict, item_ids: set, scene_ids: set, cats: list, new_days: set = frozenset()) -> str:
    op, item = ch["op"], ch["item"]
    if op == "set_field":
        if item not in item_ids:
            return f"No item {item}."
        if ch.get("field") not in catalog.EDITABLE:
            return f"Field {ch.get('field')} can't be changed here."
        if ch.get("value") is None:
            return "No value."
    elif op == "add_item":
        if item in item_ids:
            return f"{item} already exists."
        if ch.get("category") not in cats:
            return f"Unknown category {ch.get('category')}."
        if not ch.get("name"):
            return "A new item needs a name."
    elif op in ("link_scene", "unlink_scene"):
        if item not in item_ids:
            return f"No item {item}."
        if ch.get("scene") not in scene_ids:
            return f"No scene {ch.get('scene')}."
    elif op == "set_scene":
        if ch.get("scene") not in scene_ids:
            return f"No scene {ch.get('scene')}."
        if ch.get("field") not in scenes.KEPT_FIELDS:
            return f"Scene field {ch.get('field')} can't be changed here."
        day_ids = {d["id"] for d in scenes.days()} | set(new_days)
        if ch["field"] == "day" and ch.get("value") not in day_ids:
            return f"No story day {ch.get('value')}."
    elif op == "add_story_day":
        if not item.startswith("day.") or item in {d["id"] for d in scenes.days()}:
            return f"{item} isn't a new story day id (day.<name>)."
        if not ch.get("name"):
            return "A story day needs a name."
    return ""


def _current(ch: dict, bb: dict):
    if ch["op"] == "set_scene":
        s = next((x for x in (scenes.load() or {}).get("scenes", []) if x["id"] == ch.get("scene")), {})
        return s.get(ch.get("field") or "")
    e = next((x for x in bb["catalog"] if x["id"] == ch["item"]), None)
    if not e or ch["op"] != "set_field":
        return None
    v = e
    for k in ch["field"].split("."):
        v = (v or {}).get(k) if isinstance(v, dict) else None
    return v


SEARCH_TOOL = {
    "name": "search_script",
    "description": ("Search the whole current draft for a word or phrase (case-insensitive). Returns "
                    "matching lines with their scene number and registry id. Use it to find every scene "
                    "where a place, person or object appears, including mid-scene mentions, before linking."),
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {"query": {"type": "string", "description": "Word or phrase to find."}},
        "required": ["query"],
        "additionalProperties": False,
    },
}


def search_script(query: str, limit: int = 25) -> str:
    reg = scenes.load()
    d = scenes._draft(reg["draft"])
    by_number = {s["number"]: s["id"] for s in reg["scenes"]}
    q = query.lower().strip()
    hits = []
    for sc in d.numbered():
        if q in sc.heading.lower():
            hits.append(f"scene {sc.index} ({by_number.get(sc.index)}) HEADING: {sc.heading}")
        for e in sc.elements:
            t = e.text
            k = t.lower().find(q)
            if k >= 0:
                snippet = t[max(0, k - 120):k + 160]
                who = f"{e.who}: " if e.kind == "speech" else ""
                hits.append(f"scene {sc.index} ({by_number.get(sc.index)}): {who}...{snippet}...")
            if len(hits) >= limit:
                break
        if len(hits) >= limit:
            hits.append("[more matches not shown; narrow the query]")
            break
    return "\n".join(hits) or f"No matches for '{query}'."


def call_with_search(system: str, content: str, schema: dict, max_rounds: int = 8,
                     effort: str = "medium", max_tokens: int = 16000):
    """Claude with the script-search tool, answering in `schema`. Returns (data, usage, searches)."""
    messages = [{"role": "user", "content": content}]
    usage = {"in": 0, "out": 0}
    searches = []
    for _ in range(max_rounds):  # a few searches, then the answer
        try:
            with services.claude().messages.stream(
                model=services.claude_model(),
                max_tokens=max_tokens,
                system=system,
                tools=[SEARCH_TOOL],
                output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
                messages=messages,
            ) as stream:
                r = stream.get_final_message()
        except anthropic.APIStatusError as e:
            raise RuntimeError(f"Claude returned {e.status_code}: {e.message}") from e
        usage["in"] += r.usage.input_tokens
        usage["out"] += r.usage.output_tokens
        if r.stop_reason == "refusal":
            raise RuntimeError("Claude declined this request. Try rewording it.")
        if r.stop_reason == "max_tokens":
            raise RuntimeError("The answer was too long and got cut off. Ask for less at once.")
        if r.stop_reason != "tool_use":
            break
        messages.append({"role": "assistant", "content": r.content})
        results = []
        for b in r.content:
            if b.type == "tool_use":
                q = (b.input or {}).get("query", "")
                searches.append(q)
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": search_script(q)})
        messages.append({"role": "user", "content": results})
    else:
        raise RuntimeError("Claude kept searching without answering. Try a narrower request.")
    return json.loads(next(b.text for b in r.content if b.type == "text")), usage, searches


def propose(scope: dict, prompt: str, user_email: str) -> dict:
    cats = catalog.categories()
    system = RULES.format(fields=", ".join(sorted(catalog.EDITABLE)), categories=", ".join(cats))
    data, usage, searches = call_with_search(system, f"{_context(scope)}\n\nREQUEST FROM JEFF:\n{prompt}", CHANGE_SCHEMA)

    bb = repo.load_beatbook()
    item_ids = {e["id"] for e in bb["catalog"]}
    scene_ids = {s["id"] for s in scenes.load()["scenes"]}
    changes = check_changes(data["changes"], bb, cats)
    pid = uuid.uuid4().hex[:10]
    prop = {"id": pid, "scope": scope, "prompt": prompt, "summary": data["summary"],
                      "changes": changes, "by": user_email,
                      "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                      "usage": usage, "searches": searches}
    save_proposal(prop)
    return prop


def check_changes(raw: list, bb: dict, cats: list) -> list:
    """Validate a list of proposed changes; items and story days added earlier in the list count."""
    item_ids = {e["id"] for e in bb["catalog"]}
    scene_ids = {s["id"] for s in scenes.load()["scenes"]}
    new_days, out = set(), []
    for ch in raw:
        if ch["op"] != "add_item" and any(c["op"] == "add_item" and c["item"] == ch["item"] for c in out):
            item_ids = item_ids | {ch["item"]}
        out.append({**ch, "problem": _validate(ch, item_ids, scene_ids, cats, new_days),
                    "current": _current(ch, bb)})
        if ch["op"] == "add_story_day" and not out[-1]["problem"]:
            new_days.add(ch["item"])
    return out


def _set_path(entry: dict, field: str, value: str) -> None:
    keys = field.split(".")
    target = entry
    for k in keys[:-1]:
        target = target.setdefault(k, {})
    if field in ("look.faces", "look.variants"):
        value = [ln.strip() for ln in value.splitlines() if ln.strip()]
    elif field == "look.wearer":
        value = [v.strip() for v in value.split(",") if v.strip()]
    target[keys[-1]] = value


def apply(pid: str, accepted: list[int], user_name: str = "") -> dict:
    """Online: fetch GitHub's latest, apply, commit and push, all under one lock.
    Locally: apply to the working copy; Commit is a separate step."""
    p = load_proposal(pid)
    with repo.lock():
        if repo.online():
            repo.sync_locked()
        result = _apply_locked(pid, p, accepted)
        ok = [d for d in result["applied"] if d["ok"]]
        if repo.online() and ok:
            first = (p.get("prompt") or "catalog changes").strip().splitlines()[0][:72]
            msg = (f"Studio: {first}\n\n{len(ok)} change(s) accepted in Beatrice Studio"
                   + (f" by {user_name}." if user_name else "."))
            result["commit"] = repo.commit_and_push_locked(["Previs/beatbook.json", "Script/scenes.json"], msg)
        return result


def _apply_locked(pid: str, p: dict, accepted: list[int]) -> dict:
    bb = repo.load_beatbook()
    item_ids = {e["id"] for e in bb["catalog"]}
    scene_ids = {s["id"] for s in scenes.load()["scenes"]}
    cats = catalog.categories()
    reg = scenes.load()
    reg_changed = False
    new_days = set()
    done = []
    for i in sorted(accepted):
        ch = p["changes"][i]
        problem = _validate(ch, item_ids, scene_ids, cats, new_days)
        if problem:
            done.append({"index": i, "ok": False, "detail": problem})
            continue
        if ch["op"] == "add_story_day":
            reg.setdefault("days", []).append({"id": ch["item"], "name": ch["name"], "when": ch.get("value") or "", "note": ""})
            new_days.add(ch["item"])
            reg_changed = True
        elif ch["op"] == "set_scene":
            sc = next(x for x in reg["scenes"] if x["id"] == ch["scene"])
            if ch.get("value"):
                sc[ch["field"]] = ch["value"]
            else:
                sc.pop(ch["field"], None)
            reg_changed = True
        elif ch["op"] == "add_item":
            new = {"id": ch["item"], "category": ch["category"], "name": ch["name"],
                   "description": ch.get("value") or "", "build": "", "status": "needed", "scenes": []}
            bb["catalog"].append(new)
            item_ids.add(new["id"])
        else:
            e = next(x for x in bb["catalog"] if x["id"] == ch["item"])
            if ch["op"] == "set_field":
                _set_path(e, ch["field"], ch["value"])
            elif ch["op"] == "link_scene":
                if ch["scene"] not in e.setdefault("scenes", []):
                    e["scenes"].append(ch["scene"])
            elif ch["op"] == "unlink_scene":
                e["scenes"] = [s for s in e.get("scenes", []) if s != ch["scene"]]
        done.append({"index": i, "ok": True})
    repo.save_beatbook(bb)
    if reg_changed:
        scenes.save(reg)
    _prop_path(pid).unlink(missing_ok=True)
    return {"applied": done}
