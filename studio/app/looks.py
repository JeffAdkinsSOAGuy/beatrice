"""Looks: the face application (formerly Tools/looks_console) inside the Studio.

Per character: the spec (look.prompt with [FACE], look.faces, figure, default_costume) ->
face candidates -> choose one -> full-body views per costume, front first, the other views
built from the face plus the chosen front so the outfit matches -> choose one per view.

Candidates go to the 'proposed' store (Blob online, Proposed/ locally), never committed.
Chosen images are written into the repo under Previs/Looks/<id>/ and recorded in the item's
`looks`; online they go to GitHub through Git LFS and are committed and pushed at once.
"""

import base64
import re
import json
import threading
import time
import uuid
import concurrent.futures as cf
from datetime import datetime, timezone

from . import lfs, repo, services, storage

FACE_SIZE = "1024x1024"
VIEW_SIZE = "1024x1536"
# Two images at a time per app worker: more trips Azure's image rate limit (429s).
POOL = cf.ThreadPoolExecutor(max_workers=2)
_job_lock = threading.Lock()


class Blocked(Exception):
    pass


# ---------------------------------------------------------------- catalog helpers

def _cfg(bb: dict) -> dict:
    return bb.get("looks") or {}


def _entry(bb: dict, cid: str) -> dict:
    e = next((x for x in bb["catalog"] if x["id"] == cid), None)
    if not e:
        raise KeyError(cid)
    return e


def costumes_for(bb: dict, cid: str) -> list[dict]:
    out = []
    for c in bb["catalog"]:
        lk = c.get("look") or {}
        if c.get("category") == "wardrobe" and cid in (lk.get("wearer") or []):
            out.append({"id": c["id"], "name": c["name"], "costume": lk.get("costume", ""), "era": lk.get("era", "")})
    me = _entry(bb, cid)
    out.append({"id": "default", "name": "Default costume",
                "costume": (me.get("look") or {}).get("default_costume", ""), "era": ""})
    return out


def face_prompts(look: dict) -> list[str]:
    base = (look.get("prompt") or "").strip()
    lines = [x for x in (look.get("faces") or []) if x.strip()]
    if not base:
        raise ValueError("This character has no look.prompt yet. Fill in the spec first (Ask can draft it).")
    if not lines:
        return [base.replace("[FACE]", "").strip()]
    if "[FACE]" not in base:
        return [base + " " + ln for ln in lines]
    return [base.replace("[FACE]", ln) for ln in lines]


def view_prompt(look: dict, costume: dict, view_phrase: str, match_front: bool = False) -> str:
    figure = (look.get("figure") or "").strip()
    wear = (costume.get("costume") or "").strip()
    era = (costume.get("era") or "").strip()
    if match_front:
        who = ("Full-body character reference of exactly the same person as in the first reference image: "
               "same face, same features, same hair. The figure wears exactly the same outfit as in the second "
               "reference image: same garment, fabric, colour, trim, cut, buttons, jewellery and accessories, "
               "seen from a different angle. Change nothing about the clothes.")
    else:
        who = ("Full-body character reference of exactly the same person as in the reference image: "
               "same face, same features, same hair.")
    parts = [who, f"The figure is {view_phrase}.", figure,
             f"Wearing: {wear.rstrip('.')}." if wear else "",
             f"London, {era}; period-accurate cut and fabric." if era else "",
             "Standing, whole figure head to toe in frame, even studio light, plain transparent background, "
             "no text, no other people, realistic photographic style."]
    return " ".join(p for p in parts if p)


# ---------------------------------------------------------------- images

def _image_client():
    import os
    from openai import OpenAI
    ep = os.environ.get("AZURE_OPENAI_ENDPOINT", "https://jma0426.services.ai.azure.com").rstrip("/")
    token = services.credential().get_token("https://ai.azure.com/.default").token
    return OpenAI(base_url=f"{ep}/openai/v1/", api_key=token, max_retries=2)  # long 429 waits are handled in generate()


def _deployment() -> str:
    import os
    return os.environ.get("AZURE_IMAGE_DEPLOYMENT", "gpt-image-2")


def _blocked(e: Exception) -> bool:
    s = str(e).lower()
    return any(k in s for k in ("content_policy", "content_filter", "safety", "moderation"))


def _wait_for_image_slot() -> None:
    """Keep to the deployment's requests-per-minute limit across every app worker.

    The image deployment allows only a few requests a minute (IMAGE_RPM, default 2). Each start
    is recorded in a shared file; a request waits until fewer than IMAGE_RPM started in the last
    60 seconds, so batches queue instead of hitting 429s."""
    import os
    rpm = max(1, int(os.environ.get("IMAGE_RPM", "2")))
    path = repo.state_dir() / "image_starts.json"
    while True:
        with repo.lock("imagerate", timeout=60):
            now = time.time()
            try:
                starts = [t for t in json.loads(path.read_text()) if now - t < 60]
            except (OSError, ValueError):
                starts = []
            if len(starts) < rpm:
                starts.append(now)
                path.write_text(json.dumps(starts))
                return
            wait = 60 - (now - min(starts)) + 0.5
        time.sleep(min(max(wait, 1.0), 60.0))


def generate(prompt: str, size: str, refs: list[bytes] | None = None, transparent: bool = False) -> bytes:
    """Generate one image. Waits for a free slot under the deployment's rate limit, and if Azure
    still says 'too many requests' (429), waits and retries rather than failing the job."""
    import openai
    delay = 20.0
    for attempt in range(8):
        _wait_for_image_slot()
        try:
            return _generate_once(prompt, size, refs, transparent)
        except openai.RateLimitError as e:
            if attempt == 7:
                raise RuntimeError("Azure's image rate limit stayed busy for 10 minutes; generate this one again later.") from e
            after = None
            try:
                after = float(e.response.headers.get("retry-after", ""))
            except (AttributeError, TypeError, ValueError):
                pass
            time.sleep(min(max(after or delay, 5.0), 120.0))
            delay = min(delay * 1.6, 120.0)


def _generate_once(prompt: str, size: str, refs, transparent: bool) -> bytes:
    client, dep = _image_client(), _deployment()
    try:
        if refs:
            files = [(f"ref{i}.png", b, "image/png") for i, b in enumerate(refs)]
            kw = dict(model=dep, image=files if len(files) > 1 else files[0], prompt=prompt, size=size)
            try:
                r = client.images.edit(background="transparent", **kw) if transparent else client.images.edit(**kw)
            except Exception as e:
                if not transparent or "background" not in str(e).lower():
                    raise
                r = client.images.edit(**kw)
        else:
            r = client.images.generate(model=dep, prompt=prompt, size=size, n=1)
    except Exception as e:
        if _blocked(e):
            raise Blocked("Blocked by the safety filter. Reword the spec; it won't be retried.") from e
        raise
    return base64.b64decode(r.data[0].b64_json)


# ---------------------------------------------------------------- chosen images in the repo

def chosen_bytes(repo_path: str) -> bytes:
    """The bytes of a chosen image in the repo, whether the clone holds the file or an LFS pointer."""
    root = repo.require_repo()
    p = (root / repo_path).resolve()
    if root.resolve() not in p.parents or not p.exists():
        raise FileNotFoundError(repo_path)
    data = p.read_bytes()
    ptr = lfs.parse_pointer(data) if len(data) < 300 else None
    if not ptr:
        return data
    oid, size = ptr
    cache = f"Chosen/{oid}.png"
    if storage.exists(cache):
        return storage.get(cache)
    data = lfs.download(oid, size)
    storage.put(cache, data)
    return data


def _write_chosen(repo_path: str, data: bytes) -> None:
    """Online: upload to Git LFS and write the pointer. Locally: write the image (git-lfs commits it)."""
    p = repo.require_repo() / repo_path
    p.parent.mkdir(parents=True, exist_ok=True)
    if repo.online():
        ptr = lfs.upload(data)
        oid, _ = lfs.parse_pointer(ptr)
        storage.put(f"Chosen/{oid}.png", data)
        p.write_bytes(ptr)
    else:
        p.write_bytes(data)


def _save_choice(cid: str, repo_path: str, data: bytes, record, message: str, user_name: str,
                 before=None) -> str | None:
    """Write the image and record it in the item's `looks`, then (online) commit and push.
    `before(entry, root)` may write other files first (e.g. archive a version) and returns their paths."""
    with repo.lock():
        if repo.online():
            repo.sync_locked()
        bb = repo.load_beatbook()
        e = _entry(bb, cid)
        extra = before(e, _cfg(bb).get("root", "Previs/Looks")) if before else []
        _write_chosen(repo_path, data)
        record(e.setdefault("looks", {}))
        repo.save_beatbook(bb)
        if repo.online():
            return repo.commit_and_push_locked(
                [repo_path, *extra, "Previs/beatbook.json"],
                f"{message}\n\nChosen in Beatrice Studio" + (f" by {user_name}." if user_name else "."))
    return None


# ---------------------------------------------------------------- versions
# Choosing a different face archives the current face and all its views as a numbered version
# (Previs/Looks/<id>/versions/vN/), so earlier choices never disappear. The copies are LFS
# pointers to the same images, so archiving costs nothing in storage. Restore swaps one back.

def _copy_repo_file(src: str, dst: str) -> None:
    root = repo.require_repo()
    (root / dst).parent.mkdir(parents=True, exist_ok=True)
    (root / dst).write_bytes((root / src).read_bytes())


def _archive_current(e: dict, root: str, user_name: str) -> list[str]:
    """Move the current face + views into a new version record. Returns the files written."""
    lk = e.setdefault("looks", {})
    if not lk.get("face"):
        return []
    cid = e["id"]
    versions = lk.setdefault("versions", [])
    n = max([v["n"] for v in versions] or [0]) + 1
    base = f"{root}/{cid}/versions/v{n}"
    written = []
    ver = {"n": n, "face_from": lk.get("face_from"), "views": {}, "views_from": lk.get("views_from") or {},
           "archived": datetime.now(timezone.utc).isoformat(timespec="seconds"), "by": user_name}
    if (repo.require_repo() / lk["face"]).exists():
        _copy_repo_file(lk["face"], f"{base}/face.png")
        ver["face"] = f"{base}/face.png"
        written.append(ver["face"])
    for costume, views in (lk.get("views") or {}).items():
        for view, path in views.items():
            if (repo.require_repo() / path).exists():
                dst = f"{base}/{costume}/{view}.png"
                _copy_repo_file(path, dst)
                ver["views"].setdefault(costume, {})[view] = dst
                written.append(dst)
    versions.append(ver)
    # The current views were built from the old face; they now live in the version.
    lk.pop("views", None)
    lk.pop("views_from", None)
    return written


def choose_face(cid: str, candidate: str, user_name: str = "") -> dict:
    bb = repo.load_beatbook()
    if (_entry(bb, cid).get("looks") or {}).get("face_from") == candidate:
        return {"face": _entry(bb, cid)["looks"]["face"], "commit": None, "unchanged": True}
    root = _cfg(bb).get("root", "Previs/Looks")
    src = f"Looks/{cid}/candidates/{candidate}"
    data = storage.get(src)
    dst = f"{root}/{cid}/face.png"

    def record(lk):
        lk["face"] = dst
        lk["face_from"] = candidate
    commit = _save_choice(cid, dst, data, record, f"Looks: {_entry(bb, cid)['name']} face", user_name,
                          before=lambda e, r: _archive_current(e, r, user_name))
    return {"face": dst, "commit": commit}


def restore_version(cid: str, n: int, user_name: str = "") -> dict:
    """Make version n current again; the current face and views are archived first."""
    with repo.lock():
        if repo.online():
            repo.sync_locked()
        bb = repo.load_beatbook()
        e = _entry(bb, cid)
        lk = e.setdefault("looks", {})
        ver = next((v for v in lk.get("versions", []) if v["n"] == n), None)
        if not ver or not ver.get("face"):
            raise ValueError(f"No version {n} to restore.")
        root = _cfg(bb).get("root", "Previs/Looks")
        written = _archive_current(e, root, user_name)
        face = f"{root}/{cid}/face.png"
        _copy_repo_file(ver["face"], face)
        written.append(face)
        lk["face"], lk["face_from"] = face, ver.get("face_from")
        lk["views"], lk["views_from"] = {}, {}
        for costume, views in ver.get("views", {}).items():
            for view, path in views.items():
                dst = f"{root}/{cid}/{costume}/{view}.png"
                _copy_repo_file(path, dst)
                written.append(dst)
                lk["views"].setdefault(costume, {})[view] = dst
                if (ver.get("views_from") or {}).get(costume, {}).get(view):
                    lk["views_from"].setdefault(costume, {})[view] = ver["views_from"][costume][view]
        repo.save_beatbook(bb)
        if repo.online():
            return {"commit": repo.commit_and_push_locked(
                [*written, "Previs/beatbook.json"],
                f"Looks: {e['name']} restore version {n}\n\nRestored in Beatrice Studio"
                + (f" by {user_name}." if user_name else "."))}
    return {"commit": None}


def choose_view(cid: str, costume_id: str, view: str, candidate: str, user_name: str = "") -> dict:
    bb = repo.load_beatbook()
    lk = _entry(bb, cid).get("looks") or {}
    if (lk.get("views_from") or {}).get(costume_id, {}).get(view) == candidate:
        return {"view": lk["views"][costume_id][view], "commit": None, "unchanged": True}
    root = _cfg(bb).get("root", "Previs/Looks")
    data = storage.get(f"Looks/{cid}/{costume_id}/candidates/{candidate}")
    dst = f"{root}/{cid}/{costume_id}/{view}.png"

    def record(lk):
        lk.setdefault("views", {}).setdefault(costume_id, {})[view] = dst
        lk.setdefault("views_from", {}).setdefault(costume_id, {})[view] = candidate
    commit = _save_choice(cid, dst, data, record,
                          f"Looks: {_entry(bb, cid)['name']} {costume_id} {view}", user_name)
    return {"view": dst, "commit": commit}


# ---------------------------------------------------------------- state for the page

def state(cid: str) -> dict:
    bb = repo.load_beatbook()
    e = _entry(bb, cid)
    views = list(_cfg(bb).get("views", {}))
    cos = costumes_for(bb, cid)
    return {
        "id": cid, "name": e["name"], "look": e.get("look") or {}, "looks": e.get("looks") or {},
        "views": _cfg(bb).get("views", {}),
        "face_candidates": storage.list_names(f"Looks/{cid}/candidates"),
        "costumes": cos,
        "view_candidates": {c["id"]: {v: [n for n in storage.list_names(f"Looks/{cid}/{c['id']}/candidates")
                                          if n.startswith(v + "_")] for v in views} for c in cos},
        "jobs": jobs_for(cid),
    }


# ---------------------------------------------------------------- jobs

def _job_path(jid: str):
    d = repo.state_dir() / "jobs"
    d.mkdir(exist_ok=True)
    return d / f"{jid}.json"


def _write_job(job: dict) -> None:
    with _job_lock:
        _job_path(job["id"]).write_text(json.dumps(job), encoding="utf-8")


def jobs_for(cid: str, limit: int = 4) -> list[dict]:
    d = repo.state_dir() / "jobs"
    if not d.exists():
        return []
    out = []
    for f in d.glob("*.json"):
        try:
            j = json.loads(f.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if j.get("cid") == cid:
            out.append(j)
    return sorted(out, key=lambda j: j["started"], reverse=True)[:limit]


def _run(cid: str, title: str, tasks: list) -> str:
    """tasks: (label, fn). Each fn returns nothing or raises."""
    jid = uuid.uuid4().hex[:10]
    job = {"id": jid, "cid": cid, "title": title, "started": time.time(),
           "items": [{"label": label, "status": "queued", "msg": ""} for label, _ in tasks]}
    _write_job(job)

    def wrap(i, fn):
        job["items"][i]["status"] = "running"
        _write_job(job)
        try:
            fn()
            st, msg = "done", ""
        except Blocked as e:
            st, msg = "blocked", str(e)
        except Exception as e:
            st, msg = "error", f"{type(e).__name__}: {e}"[:300]
        job["items"][i].update(status=st, msg=msg)
        _write_job(job)

    for i, (_, fn) in enumerate(tasks):
        POOL.submit(wrap, i, fn)
    return jid


def start_faces(cid: str) -> str:
    bb = repo.load_beatbook()
    e = _entry(bb, cid)
    prompts = face_prompts(e.get("look") or {})
    prefix = f"Looks/{cid}/candidates"
    tasks, taken = [], set()
    for i, p in enumerate(prompts, 1):
        name = storage.next_name(prefix, f"face_{i:02d}")
        while name in taken:  # names reserved in this batch
            k = int(name.rsplit("_", 1)[1].split(".")[0]) + 1
            name = f"face_{i:02d}_{k}.png"
        taken.add(name)
        tasks.append((name, lambda p=p, name=name: storage.put(f"{prefix}/{name}", generate(p, FACE_SIZE))))
    return _run(cid, f"Faces: {e['name']}", tasks)


def start_views(cid: str, costume_id: str, views: list[str], per_view: int) -> str:
    bb = repo.load_beatbook()
    e = _entry(bb, cid)
    lk = e.get("looks") or {}
    face = lk.get("face")
    if not face:
        raise ValueError("Choose a face first; the views are generated from it.")
    others = [v for v in views if v != "front"]
    front = (lk.get("views") or {}).get(costume_id, {}).get("front")
    if others and "front" in views:
        raise ValueError("Generate the front view on its own first and choose one. "
                         "The other views are built from it so the outfit matches.")
    if others and not front:
        raise ValueError("Choose a front view for this costume first.")
    face_img = chosen_bytes(face)
    front_img = chosen_bytes(front) if others else None
    cos = next(c for c in costumes_for(bb, cid) if c["id"] == costume_id)
    allviews = _cfg(bb).get("views", {})
    prefix = f"Looks/{cid}/{costume_id}/candidates"
    tasks, taken = [], set()
    # A chosen dress-form design for this outfit is the garment to wear: the front view gets it
    # as a second reference, with its design text.
    ward = next((x for x in bb["catalog"] if x["id"] == costume_id), None) if costume_id != "default" else None
    wlooks = (ward or {}).get("looks") or {}
    garment_img = chosen_bytes(wlooks["concept"]) if wlooks.get("concept") else None
    if wlooks.get("concept_design"):
        cos = {**cos, "costume": f"{cos.get('costume', '').rstrip('.')}. Chosen design: {wlooks['concept_design']}"}
    for v in views:
        if v == "front" and garment_img:
            refs = [face_img, garment_img]
            p = view_prompt(e.get("look") or {}, cos, allviews[v]).replace(
                "same face, same features, same hair.",
                "same face, same features, same hair (first reference image). The figure wears exactly the costume "
                "shown on the dress form in the second reference image: same garment, colour, fabric, cut and trim.", 1)
        elif v == "front":
            refs, p = [face_img], view_prompt(e.get("look") or {}, cos, allviews[v])
        else:
            refs, p = [face_img, front_img], view_prompt(e.get("look") or {}, cos, allviews[v], match_front=True)
        for _ in range(per_view):
            name = storage.next_name(prefix, v)
            while name in taken:
                k = int(name.rsplit("_", 1)[1].split(".")[0]) + 1
                name = f"{v}_{k}.png"
            taken.add(name)
            tasks.append((name, lambda p=p, refs=refs, name=name:
                          storage.put(f"{prefix}/{name}", generate(p, VIEW_SIZE, refs, transparent=True))))
    return _run(cid, f"Views: {e['name']} / {cos['name']}", tasks)


# ---------------------------------------------------------------- concept images for any item
# Sets, gowns, props, dressing, effects, lighting: the same generate -> enlarge -> choose flow.
# Candidates: Looks/<id>/candidates/concept_NN_k.png. Chosen: Previs/Looks/<id>/concept.png,
# recorded as looks.concept / looks.concept_from.

PERIOD = "London, 1907-08 (Edwardian) unless stated otherwise; every object period-accurate."
AVOID = "Avoid: modern objects, plastic, printed captions, logos, watermarks; no people unless stated."
FRAMING = {
    "set": ("1536x1024", "Production design concept, photographic. A wide establishing view of the whole place "
                         "at eye level, empty of people, natural light from its own sources."),
    "set_piece": ("1024x1024", "Set design reference, photographic. The single piece of furniture or architecture, "
                               "three-quarter view, in a plain neutral studio, no people."),
    "set_dressing": ("1024x1024", "Set dressing reference, photographic. The objects as they would sit in the room, "
                                  "three-quarter view, plain neutral backdrop, no people."),
    "prop": ("1024x1024", "Prop reference photograph. The single object, three-quarter view on a plain neutral "
                          "background, sharp detail, no hands, no people."),
    "wardrobe": ("1024x1536", "Costume design reference, photographic. The complete costume displayed on a "
                              "dressmaker's form (no person), full length, front view, plain studio backdrop; every "
                              "detail of fabric, trim and fastening visible."),
    "fx": ("1536x1024", "Visual-effects concept frame, cinematic and photographic, showing the effect happening in "
                        "its setting."),
    "lighting": ("1536x1024", "Lighting study, photographic. The setting lit exactly as described, empty of people."),
}


def concept_prompts(e: dict) -> tuple[list[str], str]:
    """(prompts, size) for an item: its own look.prompt if set, else built from its details."""
    cat = e.get("category", "")
    if cat not in FRAMING:
        raise ValueError(f"Concept images aren't set up for '{cat}' items.")
    size, framing = FRAMING[cat]
    look = e.get("look") or {}
    base = (look.get("prompt") or "").strip()
    if not base:
        bits = [framing, f"Subject: {e.get('name', '')}.", (e.get("description") or "").strip()]
        if look.get("costume"):
            bits.append(f"The costume: {look['costume'].rstrip('.')}.")
        bits.append(f"{look['era']}." if look.get("era") else PERIOD)
        bits.append(AVOID)
        base = " ".join(b for b in bits if b)
    variants = [v for v in (look.get("variants") or []) if v.strip()]
    if not variants:
        return [base.replace("[VARIANT]", "").strip()], size
    if "[VARIANT]" in base:
        return [base.replace("[VARIANT]", v) for v in variants], size
    # Design options: each must look genuinely different, so its colour, fabric and cut win over
    # any given in the base description.
    return [f"{base} DESIGN OPTION (takes precedence over any colour, fabric, cut or trim given above): {v}"
            for v in variants], size


def concept_state(cid: str) -> dict:
    bb = repo.load_beatbook()
    e = _entry(bb, cid)
    lk = e.get("looks") or {}
    try:
        prompts, size = concept_prompts(e)
        err = ""
    except ValueError as x:
        prompts, size, err = [], "", str(x)
    return {"id": cid, "name": e["name"], "category": e.get("category", ""), "prompts": prompts, "size": size,
            "error": err, "own_prompt": bool((e.get("look") or {}).get("prompt")),
            "candidates": storage.list_names(f"Looks/{cid}/candidates"),
            "concept": lk.get("concept"), "concept_from": lk.get("concept_from"),
            "design": lk.get("concept_design", ""), "jobs": jobs_for(cid)}


def start_concepts(cid: str, takes: int = 2) -> str:
    bb = repo.load_beatbook()
    e = _entry(bb, cid)
    prompts, size = concept_prompts(e)
    prefix = f"Looks/{cid}/candidates"
    tasks, taken = [], set()
    for i, p in enumerate(prompts, 1):
        for _ in range(takes if len(prompts) == 1 else 1):
            name = storage.next_name(prefix, f"concept_{i:02d}")
            while name in taken:
                k = int(name.rsplit("_", 1)[1].split(".")[0]) + 1
                name = f"concept_{i:02d}_{k}.png"
            taken.add(name)
            tasks.append((name, lambda p=p, name=name: storage.put(f"{prefix}/{name}", generate(p, size))))
    return _run(cid, f"Concepts: {e['name']}", tasks)


def choose_concept(cid: str, candidate: str, user_name: str = "") -> dict:
    bb = repo.load_beatbook()
    e = _entry(bb, cid)
    if (e.get("looks") or {}).get("concept_from") == candidate:
        return {"concept": e["looks"]["concept"], "commit": None, "unchanged": True}
    root = _cfg(bb).get("root", "Previs/Looks")
    data = storage.get(f"Looks/{cid}/candidates/{candidate}")
    dst = f"{root}/{cid}/concept.png"

    # Which design option made this candidate (concept_NN_k -> option NN), so the choice locks it in.
    variants = [v for v in ((e.get("look") or {}).get("variants") or []) if v.strip()]
    design = ""
    m = re.match(r"concept_(\d+)_", candidate)
    if m and variants and 1 <= int(m.group(1)) <= len(variants):
        design = variants[int(m.group(1)) - 1]

    def record(lk):
        lk["concept"] = dst
        lk["concept_from"] = candidate
        if design:
            lk["concept_design"] = design
        else:
            lk.pop("concept_design", None)
    commit = _save_choice(cid, dst, data, record, f"Concept: {e['name']}" + (f" ({design[:60]})" if design else ""),
                          user_name)
    return {"concept": dst, "commit": commit, "design": design}
