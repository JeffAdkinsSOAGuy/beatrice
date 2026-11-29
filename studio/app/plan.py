"""Costume plan: one wardrobe item per change of clothes, per character.

Claude reads the character's scenes, the story days, the script's clothing lines and the
existing wardrobe, and proposes outfits (story day, scenes, visual description, era). The
proposal becomes an ordinary change set (add/rename items, set look.costume/era/wearer, link
scenes) that Jeff reviews and accepts like any other.
"""

import re
import uuid
from datetime import datetime, timezone

from . import ask, catalog, repo, scenes

CLOTHES = re.compile(
    r"\b(dress(ed|es)?|gown|jacket|coat|bodice|veil|blouse|apron|bow|hat|bonnet|skirt|corset|stays|suit|"
    r"waistcoat|collar|shawl|wrap|gloves?|uniform|wear(s|ing)?|black|mourning|sash|pearls|petticoat|frock|"
    r"cravat|boots|cape|cloak|robe|nightgown|nightdress|changed|still in|clothes|lace|silk|velvet|wool|"
    r"fur|ribbon|brooch|cameo|flapper|leather|darned|mended|hem|sleeve)\b", re.I)

SYSTEM = """You are the costume supervisor's assistant in Beatrice Studio, for the film "Beatrice"
(Edwardian London, with flashbacks to 1843, 1883-89 and the ghosts' trips to the 1920s, 50s and
80s). Jeff Adkins, the writer-director, decides; you propose.

Plan one character's costumes: one OUTFIT per change of clothes. Rules:
- Story days are the unit of continuity: within a story day a character keeps the same clothes
  unless the script says otherwise. A new story day usually means a new outfit, but the script
  may say a character is "still in" yesterday's clothes; follow it.
- A character who appears in scenes from another story day as an observer (e.g. Beatrice taken
  back by a ghost) keeps the outfit of the day she is living, not the period she visits.
- Outfits can change within a story day and within a scene. The ghosts (Patsy, Percella,
  Felicity) always wear the clothes of the era they are in: a scene with an era tag (1843, 1920s,
  1950s, 1980s...) means that era's clothes, so a jump between eras is a new outfit even mid-day
  or mid-scene. Any character may change mid-scene when the script says so (a quick change, a
  dress flying off and being replaced, taking off a coat). Make each such look its own outfit.
- Cover every scene the character is in (search the script for their name to find scenes where
  they appear without speaking). Every scene is in at least one outfit; a scene may be in several.
  When an outfit covers only part of a scene, say which part in `moment` (e.g. "sc 27: the red
  dress she is dancing in, until her first snap"); otherwise leave `moment` empty.
- Reuse an existing wardrobe item when it is the same outfit (keep its id; you may improve its
  name and description) - but never one that other characters also wear (e.g. ward.ghosts_1907):
  give this character their own new item instead. Scenes are registry ids (sc....), not numbers. New ids: ward.<character>_<storyday>[_<what>], lowercase, underscores.
- Names say whose and when, e.g. "Beatrice: Christmas Eve 1908, day dress (to Christmas morning)".
- costume: a visual description for image generation and the costume designer: colour, fabric,
  cut, silhouette, trim, fastenings, accessories, hair if the script says, condition (darned,
  wet, torn). Period-accurate for the era. End with "Avoid: ..." listing likely period mistakes.
  Ground it in the script; where the script is silent, make a sensible proposal consistent with
  the character and say so in `evidence` ("script silent").
- era: the year or decade the clothes are from.
- The clothing lines and scene list below already cover most of what you need. Search the script
  only to fill gaps (e.g. scenes where the character appears without speaking), several queries
  per turn, and then answer.
- British spelling. Be specific and concise."""

PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "outfits": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "existing": {"type": "boolean"},
                    "name": {"type": "string"},
                    "story_day": {"type": "string"},
                    "scenes": {"type": "array", "items": {"type": "string"}},
                    "costume": {"type": "string"},
                    "era": {"type": "string"},
                    "moment": {"type": "string"},
                    "evidence": {"type": "string"},
                },
                "required": ["id", "existing", "name", "story_day", "scenes", "costume", "era", "moment", "evidence"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["summary", "outfits"],
    "additionalProperties": False,
}


def _context(cid: str) -> str:
    reg = scenes.load()
    bb = repo.load_beatbook()
    e = next(x for x in bb["catalog"] if x["id"] == cid)
    me = next(i for i in catalog.items() if i["id"] == cid)
    by_id = {s["id"]: s for s in reg["scenes"]}
    day_name = {d["id"]: d["name"] for d in reg.get("days", [])}
    first = e["name"].split(" (")[0].split(" ")[0]

    days = "\n".join(f"{d['id']}: {d['name']} ({d.get('when', '')})" + (f" - {d['note']}" if d.get("note") else "")
                     for d in reg.get("days", []))
    scene_lines = "\n".join(
        f"{s['number']}. {s['id']} [day: {s.get('day', '?')}{'; era: ' + s['era'] if s.get('era') else ''}] {s['heading']}"
        for s in reg["scenes"])

    d = scenes._draft(reg["draft"])
    by_number = {s["number"]: s["id"] for s in reg["scenes"]}
    clothing = []
    mine = set(me["scenes"])
    for sc in d.numbered():
        sid = by_number.get(sc.index)
        for el in sc.elements:
            if el.kind == "speech":
                continue
            t = el.text
            if CLOTHES.search(t) and (sid in mine or re.search(rf"\b{re.escape(first)}\b", t, re.I)):
                clothing.append(f"scene {sc.index} ({sid}): {t[:400]}")
    wardrobe = [x for x in bb["catalog"] if x.get("category") == "wardrobe"
                and cid in ((x.get("look") or {}).get("wearer") or [])]
    ward_lines = "\n".join(
        f"{w['id']}: {w['name']} | era {(w.get('look') or {}).get('era', '')} | scenes {', '.join(w.get('scenes', [])) or '-'}"
        f"\n  costume: {(w.get('look') or {}).get('costume', '')}\n  note: {w.get('description', '')}" for w in wardrobe) or "(none)"
    look = e.get("look") or {}
    return "\n\n".join([
        f"CHARACTER: {cid} - {e['name']}\n{e.get('description', '')}\nfigure: {look.get('figure', '')}\n"
        f"default costume so far: {look.get('default_costume', '')}",
        f"SCENES WHERE {e['name'].upper()} SPEAKS OR IS LINKED: "
        + ", ".join(f"{by_id[s]['number']} ({s}, {day_name.get(by_id[s].get('day'), '?')})" for s in me["scenes"] if s in by_id),
        f"STORY DAYS:\n{days}",
        f"ALL SCENES:\n{scene_lines}",
        f"EXISTING WARDROBE FOR THIS CHARACTER:\n{ward_lines}",
        "CLOTHING LINES FROM THE SCRIPT (this character's scenes, or mentioning them):\n" + "\n".join(clothing[:120]),
    ])


def draft(cid: str, user_email: str) -> dict:
    bb = repo.load_beatbook()
    e = next((x for x in bb["catalog"] if x["id"] == cid), None)
    if not e or e.get("category") not in ("character", "extra"):
        raise KeyError(cid)
    data, usage, searches = ask.call_with_search(
        SYSTEM, _context(cid) + f"\n\nTASK: propose the costume plan for {e['name']}.", PLAN_SCHEMA,
        effort="high", max_tokens=32000, max_rounds=16)

    existing = {x["id"]: x for x in bb["catalog"]}
    reg = scenes.load()
    by_number = {str(s["number"]): s["id"] for s in reg["scenes"]}
    ids = {s["id"] for s in reg["scenes"]}
    short = cid.split(".", 1)[-1]
    changes = []
    for o in data["outfits"]:
        # Scenes sometimes come back as numbers ("27", "sc 27"); use registry ids.
        o["scenes"] = list(dict.fromkeys(
            s if s in ids else by_number.get(re.sub(r"\D", "", s), s) for s in o["scenes"]))
        # Never take over an outfit other characters wear: give this character their own.
        cur = existing.get(o["id"])
        if cur and set((cur.get("look") or {}).get("wearer") or []) - {cid}:
            o["note_shared"] = o["id"]
            o["id"] = f"ward.{short}_{o['story_day'].split('.', 1)[-1]}"
            o["existing"] = False
            while o["id"] in existing:
                o["id"] += "_2"
        oid, look = o["id"], {}
        if oid in existing and existing[oid].get("category") == "wardrobe":
            cur = existing[oid]
            look = cur.get("look") or {}
            if o["name"] != cur.get("name"):
                changes.append(_ch("set_field", oid, field="name", value=o["name"], reason="Name by story day."))
        else:
            changes.append(_ch("add_item", oid, category="wardrobe", name=o["name"],
                               value=f"{o['name']}. {o['evidence']}"[:600], reason=o["evidence"][:300]))
        if o["costume"] != look.get("costume"):
            changes.append(_ch("set_field", oid, field="look.costume", value=o["costume"], reason=o["evidence"][:300]))
        if o["era"] != look.get("era"):
            changes.append(_ch("set_field", oid, field="look.era", value=o["era"], reason="Period of the clothes."))
        if (o.get("moment") or "") != (look.get("moment") or ""):
            changes.append(_ch("set_field", oid, field="look.moment", value=o["moment"],
                               reason="Worn for only part of a scene."))
        wearers = list(dict.fromkeys([*(look.get("wearer") or []), cid]))
        if wearers != (look.get("wearer") or []):
            changes.append(_ch("set_field", oid, field="look.wearer", value=", ".join(wearers), reason=f"Worn by {e['name']}."))
        have = set((existing.get(oid) or {}).get("scenes", []))
        for sid in o["scenes"]:
            if sid not in have:
                changes.append(_ch("link_scene", oid, scene=sid, reason=f"Worn in this scene ({o['story_day']})."))
    checked = ask.check_changes(changes, bb, catalog.categories())
    table = "\n".join(f"- {o['name']} ({len(o['scenes'])} scenes){'' if o['existing'] else ' NEW'}"
                      + (f" - {o['moment']}" if o.get("moment") else "") for o in data["outfits"])
    prop = {"id": uuid.uuid4().hex[:10], "scope": {"item": cid}, "prompt": f"Costume plan for {e['name']}",
            "summary": f"{data['summary']}\n\n{table}", "changes": checked, "by": user_email,
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "usage": usage, "searches": searches,
            "outfits": data["outfits"]}
    ask.save_proposal(prop)
    return prop


def _ch(op, item, field=None, category=None, name=None, value=None, scene=None, reason=""):
    return {"op": op, "item": item, "field": field, "category": category, "name": name,
            "value": value, "scene": scene, "reason": reason}
