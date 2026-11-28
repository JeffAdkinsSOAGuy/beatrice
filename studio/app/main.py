"""Beatrice Studio: web app.

Locally:
    cd studio
    pip install -r requirements.txt
    set STUDIO_LOCAL_DEV=1  (PowerShell: $env:STUDIO_LOCAL_DEV="1")
    uvicorn app.main:app --reload --port 8790

On Azure it runs on App Service behind Google sign-in (see infra/).
"""

import os
import subprocess
from pathlib import Path

from fastapi import Body, Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse

from . import ask, catalog, repo, scenes, services
from .auth import User, current_user, require

HERE = Path(__file__).resolve().parent
VERSION = "0.2.0 (backbone)"


def _repo_or_503():
    if not repo.repo_dir():
        raise HTTPException(503, "The story repo isn't connected to this Studio yet.")
    if not scenes.load():
        raise HTTPException(503, "No scene registry yet.")

app = FastAPI(title="Beatrice Studio", version=VERSION, docs_url=None, redoc_url=None)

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
            "local": os.environ.get("STUDIO_LOCAL_DEV") == "1"}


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
    return {"draft": reg["draft"],
            "scenes": [{**s, "items": counts.get(s["id"], 0)} for s in reg["scenes"]]}


@app.get("/api/scenes/{scene_id}")
def get_scene(scene_id: str, user: User = Depends(require("read"))):
    _repo_or_503()
    try:
        t = scenes.scene_text(scene_id)
    except KeyError:
        raise HTTPException(404, f"No scene {scene_id}.")
    return {**t, "items": catalog.scene_items(scene_id)}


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
        return ask.apply(pid, [int(i) for i in body.get("accepted", [])])
    except KeyError as e:
        raise HTTPException(404, str(e))


@app.post("/api/commit")
def commit(body: dict = Body(default={}), user: User = Depends(require("commit"))):
    """Commit and push the catalog and scene registry."""
    root = repo.require_repo()

    def git(*a):
        r = subprocess.run(["git", *a], cwd=root, capture_output=True, text=True)
        return r.returncode, (r.stdout + r.stderr).strip()

    paths = ["Previs/beatbook.json", "Script/scenes.json"]
    git("add", *paths)
    code, diff = git("diff", "--cached", "--quiet", "--", *paths)
    if code == 0:
        return {"log": "Nothing to commit."}
    msg = (body.get("message") or "Studio: catalog changes").strip()
    msg += f"\n\nAccepted in Beatrice Studio by {user.name}."
    log = []
    for args in (("commit", "-m", msg), ("pull", "--rebase", "--autostash"), ("push",)):
        code, out = git(*args)
        log.append(f"$ git {args[0]}\n{out}")
        if code:
            break
    return {"log": "\n\n".join(log)}
