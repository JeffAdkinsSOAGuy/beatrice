"""Where the Studio's committed data lives: a working copy of the story repo.

Locally this is the repo the Studio sits in. On Azure (STUDIO_REPO_URL set) the app keeps its
own clone in persistent storage (/home), pulls before reading and pushes accepted changes. The
GitHub token comes from Key Vault through the GITHUB_TOKEN app setting and is passed to git as
a header on each call; it is never written into the clone's config.
"""

import base64
import io
import json
import os
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

_last_pull = 0.0


def repo_dir() -> Path | None:
    env = os.environ.get("STUDIO_REPO_DIR")
    p = Path(env) if env else Path(__file__).resolve().parents[2]
    return p if (p / "Previs" / "beatbook.json").exists() else None


def require_repo() -> Path:
    p = repo_dir()
    if not p:
        raise RuntimeError("The story repo isn't connected to this Studio yet.")
    return p


def state_dir() -> Path:
    """Shared, uncommitted working state (pending proposals, locks). Survives restarts."""
    env = os.environ.get("STUDIO_STATE_DIR")
    p = Path(env) if env else Path(__file__).resolve().parents[2] / "Proposed" / "studio-state"
    p.mkdir(parents=True, exist_ok=True)
    return p


# ---------------------------------------------------------------- git

def _auth_args() -> list[str]:
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token or token.startswith("@Microsoft.KeyVault"):
        return []
    basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    return ["-c", f"http.https://github.com/.extraheader=Authorization: Basic {basic}"]


def git(*args, cwd: Path | None = None) -> tuple[int, str]:
    env = {**os.environ, "GIT_LFS_SKIP_SMUDGE": "1", "GIT_TERMINAL_PROMPT": "0"}
    r = subprocess.run(["git", *_auth_args(),
                        "-c", "user.name=Beatrice Studio", "-c", "user.email=studio@beatrice.invalid",
                        *args], cwd=cwd or require_repo(), capture_output=True, text=True, env=env)
    out = (r.stdout + r.stderr).strip()
    token = os.environ.get("GITHUB_TOKEN", "")
    if token and len(token) > 8:
        out = out.replace(token, "***")
    return r.returncode, out


@contextmanager
def lock(name: str = "git", timeout: float = 120):
    """A lock shared by all workers (a file created exclusively)."""
    path = state_dir() / f"{name}.lock"
    start = time.time()
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
            break
        except FileExistsError:
            if time.time() - path.stat().st_mtime > 600:  # stale lock from a crashed worker
                path.unlink(missing_ok=True)
                continue
            if time.time() - start > timeout:
                raise RuntimeError("Another change is being saved; try again in a moment.")
            time.sleep(0.3)
    try:
        yield
    finally:
        path.unlink(missing_ok=True)


def ensure_clone() -> str:
    """On Azure: clone the story repo on first start. Locally: nothing to do."""
    url = os.environ.get("STUDIO_REPO_URL")
    target = os.environ.get("STUDIO_REPO_DIR")
    if not url or not target:
        return "local"
    t = Path(target)
    if (t / ".git").exists():
        return "present"
    t.parent.mkdir(parents=True, exist_ok=True)
    with lock("clone", timeout=600):
        if (t / ".git").exists():
            return "present"
        from dulwich import porcelain
        try:
            porcelain.clone(url, str(t), depth=50, checkout=False, errstream=io.BytesIO(), **_creds())
            r = _open(t)
            try:
                porcelain.reset(r, "hard", r.refs[b"HEAD"])  # checkout, LFS files as pointers
            finally:
                r.close()
        except Exception as e:
            raise RuntimeError(f"Could not clone the story repo: {_scrub(str(e))[-400:]}") from e
    return "cloned"


class _LfsPointers:
    """Git LFS filter that does nothing: large files (images, audio) stay as their small pointer
    files. The Studio only reads and writes JSON and scripts."""

    def clean(self, data: bytes) -> bytes:
        return data

    def smudge(self, data: bytes, path: bytes = b"") -> bytes:
        return data

    def cleanup(self) -> None:
        pass

    def reuse(self, config, filter_name: str) -> bool:
        return True


def _open(path=None):
    from dulwich.filters import FilterContext, FilterRegistry
    from dulwich.repo import Repo
    r = Repo(str(path or require_repo()))
    reg = FilterRegistry(r.get_config_stack(), r)
    reg.register_driver("lfs", _LfsPointers())
    r.filter_context = FilterContext(reg)
    return r


# Online (Azure) the app uses dulwich, a pure-Python git: App Service's Python image has no
# git program. The clone never holds unpushed work: every accepted change is committed and
# pushed at once, so updating is simply "fetch and move to GitHub's main".

def online() -> bool:
    return bool(os.environ.get("STUDIO_REPO_URL"))


def _token() -> str:
    t = os.environ.get("GITHUB_TOKEN", "").strip()
    return "" if t.startswith("@Microsoft.KeyVault") else t


def _creds() -> dict:
    t = _token()
    return {"username": "x-access-token", "password": t} if t else {}


def _scrub(text: str) -> str:
    t = _token()
    return text.replace(t, "***") if t and len(t) > 8 else text


def sync_locked() -> None:
    """Move the clone to GitHub's latest main. Call while holding lock()."""
    global _last_pull
    from dulwich import porcelain
    r = _open()
    try:
        res = porcelain.fetch(r, "origin", outstream=io.StringIO(), errstream=io.BytesIO(), **_creds())
        head = res.refs[b"refs/heads/main"]
        r.refs[b"refs/heads/main"] = head
        porcelain.reset(r, "hard", head)
    except Exception as e:
        raise RuntimeError(f"Could not update from GitHub: {_scrub(str(e))[-400:]}") from e
    finally:
        r.close()
    _last_pull = time.time()


def sync(max_age: float = 60) -> None:
    """Pull if the last pull is older than max_age seconds (online only)."""
    if not online() or time.time() - _last_pull < max_age:
        return
    with lock():
        sync_locked()


def commit_and_push_locked(paths: list[str], message: str) -> str:
    """Commit the given repo-relative paths and push to GitHub. Call while holding lock()."""
    from dulwich import porcelain
    root = require_repo()
    r = _open(root)
    who = b"Beatrice Studio <studio@beatrice.invalid>"
    try:
        porcelain.add(r, [str(root / p) for p in paths])
        sha = porcelain.commit(r, message=message.encode("utf-8"), author=who, committer=who)
        porcelain.push(r, "origin", b"refs/heads/main", outstream=io.BytesIO(), errstream=io.BytesIO(), **_creds())
        return sha.decode()[:7]
    except Exception as e:
        # Leave the clone matching GitHub; the change can simply be applied again.
        try:
            r.close()
            sync_locked()
        except Exception:
            pass
        raise RuntimeError(f"Saved nothing: GitHub refused the change ({_scrub(str(e))[-300:]}). "
                           "Apply it again.") from e
    finally:
        r.close()


# ---------------------------------------------------------------- data files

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
