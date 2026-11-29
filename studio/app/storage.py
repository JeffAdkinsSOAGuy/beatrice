"""Generated but unchosen material (image candidates): never committed.

Online (STUDIO_STORAGE set): the private Blob container 'proposed'.
Locally without it: the repo's Proposed/ folder (git-ignored), same paths.
Paths look like 'Looks/char.mary/candidates/face_01_1.png'.
"""

import os
from pathlib import Path

CONTAINER = "proposed"


def _blob():
    if not os.environ.get("STUDIO_STORAGE"):
        return None
    from . import services
    return services.blobs().get_container_client(CONTAINER)


def _local(path: str) -> Path:
    from . import repo
    base = Path(os.environ.get("STUDIO_PROPOSED_DIR") or (Path(__file__).resolve().parents[2] / "Proposed"))
    p = (base / path).resolve()
    if base.resolve() not in p.parents:
        raise ValueError("Bad path.")
    return p


def _check(path: str) -> str:
    path = path.replace("\\", "/").lstrip("/")
    if ".." in path.split("/"):
        raise ValueError("Bad path.")
    return path


def put(path: str, data: bytes, content_type: str = "image/png") -> None:
    path = _check(path)
    c = _blob()
    if c:
        from azure.storage.blob import ContentSettings
        c.upload_blob(path, data, overwrite=True, content_settings=ContentSettings(content_type=content_type))
    else:
        p = _local(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)


def get(path: str) -> bytes:
    path = _check(path)
    c = _blob()
    if c:
        return c.download_blob(path).readall()
    return _local(path).read_bytes()


def exists(path: str) -> bool:
    path = _check(path)
    c = _blob()
    if c:
        return c.get_blob_client(path).exists()
    return _local(path).exists()


def list_names(prefix: str) -> list[str]:
    """File names (not paths) directly under prefix, sorted."""
    prefix = _check(prefix).rstrip("/") + "/"
    c = _blob()
    if c:
        names = [b.name[len(prefix):] for b in c.list_blobs(name_starts_with=prefix)]
        return sorted(n for n in names if n and "/" not in n)
    d = _local(prefix)
    return sorted(f.name for f in d.iterdir() if f.is_file() and f.stat().st_size > 0) if d.exists() else []


def next_name(prefix: str, stem: str) -> str:
    """'face_01' -> 'face_01_3.png' when _1 and _2 exist."""
    have = set(list_names(prefix))
    k = 1
    while f"{stem}_{k}.png" in have:
        k += 1
    return f"{stem}_{k}.png"
