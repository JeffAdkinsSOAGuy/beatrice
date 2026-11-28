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

from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse

from . import services
from .auth import User, current_user, require

HERE = Path(__file__).resolve().parent
VERSION = "0.1.0 (skeleton)"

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
