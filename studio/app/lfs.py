"""Git LFS for the online Studio (no git-lfs program there).

PNGs and other media in the story repo are LFS files: git stores a small pointer and the
bytes live in GitHub's LFS storage. When the Studio commits a chosen image online it uploads
the bytes here first and commits only the pointer, exactly as git-lfs would. Chosen images
committed elsewhere are downloaded the same way for display.
"""

import hashlib
import os
import re

import httpx

POINTER_RE = re.compile(rb"^version https://git-lfs\.github\.com/spec/v1\noid sha256:([0-9a-f]{64})\nsize (\d+)\n?$")


def _repo_url() -> str:
    url = os.environ.get("STUDIO_REPO_URL", "").rstrip("/")
    if not url:
        raise RuntimeError("No story repo URL configured.")
    return url if url.endswith(".git") else url + ".git"


def _auth():
    from .repo import _token
    t = _token()
    if not t:
        raise RuntimeError("No GitHub token configured.")
    return ("x-access-token", t)


def pointer(data: bytes) -> bytes:
    oid = hashlib.sha256(data).hexdigest()
    return f"version https://git-lfs.github.com/spec/v1\noid sha256:{oid}\nsize {len(data)}\n".encode()


def parse_pointer(text: bytes):
    m = POINTER_RE.match(text.strip() + b"\n")
    return (m.group(1).decode(), int(m.group(2))) if m else None


def _batch(operation: str, oid: str, size: int) -> dict:
    r = httpx.post(f"{_repo_url()}/info/lfs/objects/batch", auth=_auth(), timeout=60,
                   headers={"Accept": "application/vnd.git-lfs+json",
                            "Content-Type": "application/vnd.git-lfs+json"},
                   json={"operation": operation, "transfers": ["basic"],
                         "objects": [{"oid": oid, "size": size}]})
    r.raise_for_status()
    obj = r.json()["objects"][0]
    if obj.get("error"):
        raise RuntimeError(f"Git LFS {operation} refused: {obj['error'].get('message')}")
    return obj.get("actions") or {}


def upload(data: bytes) -> bytes:
    """Upload bytes to GitHub LFS (if not already there); return the pointer file content."""
    oid, size = hashlib.sha256(data).hexdigest(), len(data)
    actions = _batch("upload", oid, size)
    up = actions.get("upload")
    if up:  # no 'upload' action means GitHub already has the object
        r = httpx.put(up["href"], content=data, headers=up.get("header", {}), timeout=300)
        r.raise_for_status()
        ver = actions.get("verify")
        if ver:
            httpx.post(ver["href"], headers={**ver.get("header", {}),
                                             "Content-Type": "application/vnd.git-lfs+json"},
                       json={"oid": oid, "size": size}, auth=_auth(), timeout=60).raise_for_status()
    return pointer(data)


def download(oid: str, size: int) -> bytes:
    dl = _batch("download", oid, size).get("download")
    if not dl:
        raise RuntimeError("Git LFS has no download for that file.")
    r = httpx.get(dl["href"], headers=dl.get("header", {}), timeout=300, follow_redirects=True)
    r.raise_for_status()
    if hashlib.sha256(r.content).hexdigest() != oid:
        raise RuntimeError("Downloaded image doesn't match its LFS pointer.")
    return r.content
