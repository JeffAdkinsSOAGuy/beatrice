"""Beatrice Studio: web app.

Locally:
    cd studio
    pip install -r requirements.txt
    set STUDIO_LOCAL_DEV=1  (PowerShell: $env:STUDIO_LOCAL_DEV="1")
    uvicorn app.main:app --reload --port 8790

On Azure it runs on App Service behind Google sign-in (see infra/).
"""

import os
from pathlib import Path

from fastapi import Body, Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse

from . import ask, catalog, repo, scenes, services
from .auth import User, current_user, require

HERE = Path(__file__).resolve().parent
VERSION = "0.6.1 (design options, outfits mid-scene)"


def _repo_or_503():
    if not repo.repo_dir():
        try:
            repo.ensure_clone()
        except Exception as e:  # any failure becomes a readable message, not a crash
            raise HTTPException(503, f"Couldn't get the story repo: {e}")
        if not repo.repo_dir():
            raise HTTPException(503, "The story repo isn't connected to this Studio yet.")
    try:
        repo.sync(max_age=60)
    except Exception as e:
        raise HTTPException(503, f"Couldn't update from GitHub: {e}")
    if not scenes.load():
        raise HTTPException(503, "No scene registry yet.")

app = FastAPI(title="Beatrice Studio", version=VERSION, docs_url=None, redoc_url=None)


@app.on_event("startup")
def _clone_on_start():
    try:
        print("story repo:", repo.ensure_clone(), flush=True)
    except Exception as e:  # the app still starts; pages report the problem
        print("story repo: clone failed:", e, flush=True)

MODULES = [
    {"id": "script", "name": "Script", "status": "partly built (local tools)",
     "about": "Drafts, compare, table-read audio."},
    {"id": "design", "name": "Breakdown & Design", "status": "partly built (local tools)",
     "about": "Catalog items tied to scenes and beats; descriptions, concept images, looks."},
    {"id": "previs", "name": "Previs", "status": "planned",
     "about": "Beat book blocking and Unreal properties; the manifest for Render."},
    {"id": "legal", "name": "Legal", "status": "planned",
     "about": "Ready to shop: registration, title search, clearance list. Finding the lawyer."},
    {"id": "casting", "name": "Casting & Read-through", "status": "planned",
     "about": "Roles and breakdowns, auditions, sides, read-through sessions."},
]


@app.get("/")
def index():
    return FileResponse(HERE / "static" / "index.html")


@app.get("/api/health")
def health():
    return {"ok": True, "version": VERSION}


@app.get("/api/me")
def me(user: User = Depends(current_user)):
    return {"email": user.email, "name": user.name, "role": user.role,
            "abilities": sorted(user.abilities), "modules": MODULES, "version": VERSION,
            "local": os.environ.get("STUDIO_LOCAL_DEV") == "1", "online_repo": repo.online()}


@app.get("/api/check")
def check(user: User = Depends(require("admin"))):
    """Owner only: prove the app can reach Claude and storage with its own identity."""
    out = {}
    try:
        import anthropic
        r = services.claude().messages.create(
            model=services.claude_model(),
            max_tokens=2000,
            output_config={"effort": "low"},
            messages=[{"role": "user", "content":
                       "Reply with one short sentence confirming you can read this, in British English."}],
        )
        if r.stop_reason == "refusal":
            out["claude"] = {"ok": False, "detail": "refused"}
        else:
            text = next((b.text for b in r.content if b.type == "text"), "")
            out["claude"] = {"ok": True, "model": r.model, "reply": text}
    except anthropic.NotFoundError as e:
        out["claude"] = {"ok": False, "detail": f"Deployment not found: {e.message}"}
    except anthropic.PermissionDeniedError as e:
        out["claude"] = {"ok": False, "detail": f"Permission denied: {e.message}"}
    except anthropic.AuthenticationError as e:
        out["claude"] = {"ok": False, "detail": f"Sign-in to Foundry failed: {e.message}"}
    except anthropic.APIStatusError as e:
        out["claude"] = {"ok": False, "detail": f"{e.status_code}: {e.message}"}
    except Exception as e:  # connection, credential, settings
        out["claude"] = {"ok": False, "detail": f"{type(e).__name__}: {e}"}
    try:
        names = [c.name for c in services.blobs().list_containers()]
        out["storage"] = {"ok": True, "containers": names}
    except Exception as e:
        out["storage"] = {"ok": False, "detail": f"{type(e).__name__}: {e}"}
    return out


# ---------------------------------------------------------------- backbone

@app.get("/api/scenes")
def list_scenes(user: User = Depends(require("read"))):
    _repo_or_503()
    reg = scenes.load()
    counts = {}
    for it in catalog.items():
        for s in it["scenes"]:
            counts[s] = counts.get(s, 0) + 1
    return {"draft": reg["draft"], "days": reg.get("days", []),
            "scenes": [{**s, "items": counts.get(s["id"], 0)} for s in reg["scenes"]]}


@app.get("/api/scenes/{scene_id}")
def get_scene(scene_id: str, user: User = Depends(require("read"))):
    _repo_or_503()
    try:
        t = scenes.scene_text(scene_id)
    except KeyError:
        raise HTTPException(404, f"No scene {scene_id}.")
    day = next((d for d in scenes.days() if d["id"] == t.get("day")), None)
    return {**t, "items": catalog.scene_items(scene_id), "day_info": day}


@app.get("/api/items")
def list_items(user: User = Depends(require("read"))):
    _repo_or_503()
    return {"items": catalog.items(), "categories": catalog.categories()}


@app.get("/api/items/{item_id}")
def get_item(item_id: str, user: User = Depends(require("read"))):
    _repo_or_503()
    try:
        it = catalog.item(item_id)
    except KeyError:
        raise HTTPException(404, f"No item {item_id}.")
    reg = {s["id"]: s for s in scenes.load()["scenes"]}
    it["scene_details"] = [reg[s] for s in it["scenes_linked"] if s in reg]
    return it


@app.post("/api/ask")
def post_ask(body: dict = Body(...), user: User = Depends(require("ask"))):
    _repo_or_503()
    prompt = (body.get("prompt") or "").strip()
    if not prompt:
        raise HTTPException(400, "Type a request first.")
    scope = {k: body.get(k) for k in ("scene", "item") if body.get(k)}
    try:
        return ask.propose(scope, prompt, user.email)
    except RuntimeError as e:
        raise HTTPException(502, str(e))


@app.post("/api/proposals/{pid}/apply")
def apply_proposal(pid: str, body: dict = Body(...), user: User = Depends(require("edit"))):
    _repo_or_503()
    try:
        return ask.apply(pid, [int(i) for i in body.get("accepted", [])], user.name)
    except KeyError as e:
        raise HTTPException(404, str(e))
    except RuntimeError as e:
        raise HTTPException(502, str(e))


@app.post("/api/commit")
def commit(body: dict = Body(default={}), user: User = Depends(require("commit"))):
    """Commit and push the catalog and scene registry (local only; online, Apply saves to GitHub)."""
    if repo.online():
        return {"log": "Online, accepted changes are saved to GitHub as soon as you apply them."}
    repo.require_repo()
    paths = ["Previs/beatbook.json", "Script/scenes.json", "Previs/Looks"]
    msg = (body.get("message") or "Studio: catalog changes").strip()
    msg += f"\n\nAccepted in Beatrice Studio by {user.name}."
    log = []
    with repo.lock():
        repo.git("add", *paths)
        code, _ = repo.git("diff", "--cached", "--quiet", "--", *paths)
        if code == 0:
            return {"log": "Nothing to commit."}
        for args in (("commit", "-m", msg), ("pull", "--rebase", "--autostash"), ("push",)):
            code, out = repo.git(*args)
            log.append(f"$ git {args[0]}\n{out}")
            if code:
                break
    return {"log": "\n\n".join(log)}


# ---------------------------------------------------------------- previs (the beat book viewer)
# The existing viewer (Previs/beatbook.html) loads 'beatbook.json' from beside itself, so the
# Studio serves both from the story repo, always the current versions.

@app.get("/previs/")
def previs_viewer(user: User = Depends(require("read"))):
    _repo_or_503()
    return FileResponse(repo.require_repo() / "Previs" / "beatbook.html", media_type="text/html")


@app.get("/previs/beatbook.json")
def previs_data(user: User = Depends(require("read"))):
    _repo_or_503()
    return FileResponse(repo.beatbook_path(), media_type="application/json",
                        headers={"Cache-Control": "no-store"})


# ---------------------------------------------------------------- looks (the face application)

from fastapi.responses import Response  # noqa: E402
from . import looks, storage  # noqa: E402


def _looks_call(fn, *a):
    try:
        return fn(*a)
    except KeyError as e:
        raise HTTPException(404, f"Not found: {e}")
    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(400, str(e))
    except RuntimeError as e:
        raise HTTPException(502, str(e))


@app.get("/api/looks/{cid}")
def looks_state(cid: str, user: User = Depends(require("read"))):
    _repo_or_503()
    return _looks_call(looks.state, cid)


@app.post("/api/looks/{cid}/faces")
def looks_faces(cid: str, user: User = Depends(require("edit"))):
    _repo_or_503()
    return {"job": _looks_call(looks.start_faces, cid)}


@app.post("/api/looks/{cid}/views")
def looks_views(cid: str, body: dict = Body(...), user: User = Depends(require("edit"))):
    _repo_or_503()
    per = max(1, min(4, int(body.get("per_view", 2))))
    return {"job": _looks_call(looks.start_views, cid, body["costume"], list(body.get("views", [])), per)}


@app.post("/api/looks/{cid}/choose_face")
def looks_choose_face(cid: str, body: dict = Body(...), user: User = Depends(require("edit"))):
    _repo_or_503()
    return _looks_call(looks.choose_face, cid, body["file"], user.name)


@app.post("/api/looks/{cid}/choose_view")
def looks_choose_view(cid: str, body: dict = Body(...), user: User = Depends(require("edit"))):
    _repo_or_503()
    return _looks_call(looks.choose_view, cid, body["costume"], body["view"], body["file"], user.name)


@app.get("/api/image")
def image(p: str, user: User = Depends(require("read"))):
    """A candidate (Looks/...) from the proposed store, or a chosen image (Previs/Looks/...) from the repo."""
    _repo_or_503()
    try:
        if p.startswith("Previs/Looks/"):
            data = looks.chosen_bytes(p)
        elif p.startswith("Looks/"):
            data = storage.get(p)
        else:
            raise HTTPException(400, "Not an image path.")
    except (FileNotFoundError, KeyError):
        raise HTTPException(404, "No such image.")
    except HTTPException:
        raise
    except Exception as e:
        if "BlobNotFound" in type(e).__name__ or "ResourceNotFound" in type(e).__name__:
            raise HTTPException(404, "No such image.")
        raise HTTPException(502, f"Couldn't load the image: {e}")
    return Response(data, media_type="image/png", headers={"Cache-Control": "private, max-age=86400"})


# ---------------------------------------------------------------- concept images (sets, gowns, props...)

@app.get("/api/concepts/{cid}")
def concepts_state(cid: str, user: User = Depends(require("read"))):
    _repo_or_503()
    return _looks_call(looks.concept_state, cid)


@app.post("/api/concepts/{cid}/generate")
def concepts_generate(cid: str, body: dict = Body(default={}), user: User = Depends(require("edit"))):
    _repo_or_503()
    takes = max(1, min(4, int(body.get("takes", 2))))
    return {"job": _looks_call(looks.start_concepts, cid, takes)}


@app.post("/api/concepts/{cid}/choose")
def concepts_choose(cid: str, body: dict = Body(...), user: User = Depends(require("edit"))):
    _repo_or_503()
    return _looks_call(looks.choose_concept, cid, body["file"], user.name)


@app.post("/api/looks/{cid}/restore")
def looks_restore(cid: str, body: dict = Body(...), user: User = Depends(require("edit"))):
    _repo_or_503()
    return _looks_call(looks.restore_version, cid, int(body["version"]), user.name)


# ---------------------------------------------------------------- costume plan and story days

from . import plan  # noqa: E402


@app.post("/api/plan/{cid}")
def costume_plan(cid: str, user: User = Depends(require("ask"))):
    _repo_or_503()
    try:
        return plan.draft(cid, user.email)
    except KeyError:
        raise HTTPException(404, f"No character {cid}.")
    except RuntimeError as e:
        raise HTTPException(502, str(e))


@app.get("/api/wardrobe/{cid}")
def wardrobe_for(cid: str, user: User = Depends(require("read"))):
    _repo_or_503()
    bb = repo.load_beatbook()
    reg = scenes.load()
    num = {s["id"]: s["number"] for s in reg["scenes"]}
    day = {s["id"]: s.get("day") for s in reg["scenes"]}
    names = {d["id"]: d["name"] for d in reg.get("days", [])}
    out = []
    for w in bb["catalog"]:
        lk = w.get("look") or {}
        if w.get("category") == "wardrobe" and cid in (lk.get("wearer") or []):
            sc = sorted(w.get("scenes", []), key=lambda s: num.get(s, 999))
            days = list(dict.fromkeys(names.get(day.get(s), "?") for s in sc))
            out.append({"id": w["id"], "name": w["name"], "era": lk.get("era", ""), "scenes": [num.get(s) for s in sc],
                        "days": days, "moment": lk.get("moment", ""),
                        "has_concept": bool((w.get("looks") or {}).get("concept"))})
    out.sort(key=lambda w: (w["scenes"] or [999])[0])
    return {"wardrobe": out}
