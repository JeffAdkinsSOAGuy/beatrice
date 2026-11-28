"""Where the Studio's committed data lives: a working copy of the story repo.

Locally this is the repo the Studio sits in. On Azure it will be a clone the app keeps in
/home (persistent), pulled on start and pushed when changes are accepted (needs a GitHub
token; not connected yet). Set STUDIO_REPO_DIR to override.
"""

import json
import os
import sys
from pathlib import Path


def repo_dir() -> Path | None:
    env = os.environ.get("STUDIO_REPO_DIR")
    if env:
        p = Path(env)
    else:
        p = Path(__file__).resolve().parents[2]
    return p if (p / "Previs" / "beatbook.json").exists() else None


def require_repo() -> Path:
    p = repo_dir()
    if not p:
        raise RuntimeError("The story repo isn't connected to this Studio yet.")
    return p


def beatbook_path() -> Path:
    return require_repo() / "Previs" / "beatbook.json"


def load_beatbook() -> dict:
    return json.loads(beatbook_path().read_text(encoding="utf-8"))


def save_beatbook(d: dict) -> None:
    """Same formatting as the looks console, so diffs stay small."""
    p = beatbook_path()
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n")
    os.replace(tmp, p)


def data_dir() -> Path:
    """Module data (legal checklist, casting roles...). Not 'Studio/': on Windows that is the
    same folder as the app's 'studio/'."""
    p = require_repo() / "Data"
    p.mkdir(exist_ok=True)
    return p


def drafts_dir() -> Path:
    return require_repo() / "Script" / "drafts"


def compare_module():
    """The draft parser and scene matcher from Tools/script_compare."""
    tools = str(require_repo() / "Tools" / "script_compare")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import fountain_compare
    return fountain_compare
