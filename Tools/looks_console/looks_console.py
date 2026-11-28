"""Beatrice Looks console.

A local web page for building character looks from the catalog in Previs/beatbook.json:
generate face candidates, choose one, generate full-body cut-outs per costume and view,
choose those, and commit the choices to Git.

Run from anywhere inside the repo:
    python Tools/looks_console/looks_console.py
Then open http://127.0.0.1:8770 (it opens by itself).

Environment (same as beatrice_faces.py):
    AZURE_OPENAI_ENDPOINT    base address, e.g. https://jma0426.services.ai.azure.com
    AZURE_IMAGE_DEPLOYMENT   image deployment name (case-sensitive)
    AZURE_OPENAI_API_KEY     optional; without it, Entra ID (az login) is used
    LOOKS_FAKE=1             optional; draws placeholder images instead of calling Azure

Only the catalog's `look` and `looks` fields are written. Candidates go to
Proposed/Looks/<id>/... and are never committed; chosen images are copied to Previs/Looks/.
"""

import base64
import concurrent.futures as cf
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent  # repo root (the Unreal project folder)
CATALOG = ROOT / "Previs" / "beatbook.json"
PORT = int(os.environ.get("LOOKS_PORT", "8770"))
FAKE = os.environ.get("LOOKS_FAKE") == "1"
WORKERS = int(os.environ.get("LOOKS_WORKERS", "3"))

FACE_SIZE = "1024x1024"
VIEW_SIZE = "1024x1536"

_lock = threading.Lock()  # guards catalog read-modify-write and job table
JOBS = {}
POOL = cf.ThreadPoolExecutor(max_workers=WORKERS)


# ---------------------------------------------------------------- catalog

def load():
    with open(CATALOG, encoding="utf-8") as f:
        return json.load(f)


def save(d):
    tmp = CATALOG.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(d, f, indent=2, ensure_ascii=False)
    os.replace(tmp, CATALOG)


def entry(d, cid):
    for c in d["catalog"]:
        if c["id"] == cid:
            return c
    raise KeyError(cid)


def update_entry(cid, fn):
    """Re-read the catalog, apply fn to one entry, write it back."""
    with _lock:
        d = load()
        fn(entry(d, cid))
        save(d)


def cfg(d):
    return d.get("looks") or {}


def rel(p):
    return Path(p).resolve().relative_to(ROOT).as_posix()


def looks_dir(d, cid):
    return ROOT / cfg(d).get("root", "Previs/Looks") / cid


def proposed_dir(d, cid):
    """Unchosen candidates: local only, never committed."""
    return ROOT / cfg(d).get("proposed", "Proposed/Looks") / cid


def costumes_for(d, cid):
    out = []
    for c in d["catalog"]:
        lk = c.get("look") or {}
        if c.get("category") == "wardrobe" and cid in (lk.get("wearer") or []):
            out.append({"id": c["id"], "name": c["name"], "costume": lk.get("costume", ""),
                        "era": lk.get("era", "")})
    me = entry(d, cid)
    out.append({"id": "default", "name": "Default costume",
                "costume": (me.get("look") or {}).get("default_costume", ""), "era": ""})
    return out


def candidates(folder, prefix):
    if not folder.exists():
        return []
    # zero-byte files are names reserved by a running job
    return sorted(rel(p) for p in folder.glob(prefix + "*.png") if p.stat().st_size > 0)


def state():
    d = load()
    people = []
    for c in d["catalog"]:
        if c.get("category") not in ("character", "extra"):
            continue
        base = proposed_dir(d, c["id"])
        views = {}
        for cos in costumes_for(d, c["id"]):
            vdir = base / cos["id"] / "candidates"
            views[cos["id"]] = {v: candidates(vdir, v + "_") for v in cfg(d).get("views", {})}
        people.append({
            "id": c["id"], "name": c["name"], "category": c["category"],
            "description": c.get("description", ""), "status": c.get("status", ""),
            "look": c.get("look") or {}, "looks": c.get("looks") or {},
            "face_candidates": candidates(base / "candidates", "face_"),
            "costumes": costumes_for(d, c["id"]), "view_candidates": views,
        })
    with _lock:
        jobs = [dict(j, items=list(j["items"])) for j in JOBS.values()]
    return {"people": people, "views": cfg(d).get("views", {}), "jobs": jobs,
            "fake": FAKE, "git": git_available()}


# ---------------------------------------------------------------- prompts

def face_prompts(look):
    base = (look.get("prompt") or "").strip()
    lines = [x for x in (look.get("faces") or []) if x.strip()]
    if not base:
        raise ValueError("This entry has no look.prompt yet. Fill in the spec first.")
    if not lines:
        return [base.replace("[FACE]", "").strip()]
    if "[FACE]" not in base:
        return [base + " " + ln for ln in lines]
    return [base.replace("[FACE]", ln) for ln in lines]


def view_prompt(look, costume, view_phrase, match_front=False):
    figure = (look.get("figure") or "").strip()
    wear = (costume.get("costume") or "").strip()
    era = (costume.get("era") or "").strip()
    if match_front:
        who = ("Full-body character reference of exactly the same person as in the first "
               "reference image: same face, same features, same hair. The figure wears exactly "
               "the same outfit as in the second reference image: same garment, fabric, colour, "
               "trim, cut, buttons, jewellery and accessories, seen from a different angle. "
               "Change nothing about the clothes.")
    else:
        who = ("Full-body character reference of exactly the same person as in the reference "
               "image: same face, same features, same hair.")
    parts = [
        who,
        f"The figure is {view_phrase}.",
        figure,
        f"Wearing: {wear.rstrip('.')}." if wear else "",
        f"London, {era}; period-accurate cut and fabric." if era else "",
        "Standing, whole figure head to toe in frame, even studio light, plain transparent "
        "background, no text, no other people, realistic photographic style.",
    ]
    return " ".join(p for p in parts if p)


# ---------------------------------------------------------------- image backend

def make_client():
    from openai import OpenAI
    ep = os.environ.get("AZURE_OPENAI_ENDPOINT", "").strip().rstrip("/")
    if not ep:
        raise RuntimeError("Set AZURE_OPENAI_ENDPOINT to the base address.")
    ep = re.split(r"/(openai|api/projects)(/|$)", ep)[0]
    base = ep + "/openai/v1/"
    key = os.environ.get("AZURE_OPENAI_API_KEY")
    if not key:
        from azure.identity import DefaultAzureCredential
        key = DefaultAzureCredential().get_token("https://ai.azure.com/.default").token
    return OpenAI(base_url=base, api_key=key, max_retries=4)


def deployment():
    dep = os.environ.get("AZURE_IMAGE_DEPLOYMENT")
    if not dep and not FAKE:
        raise RuntimeError("Set AZURE_IMAGE_DEPLOYMENT to your image deployment name.")
    return dep


class Blocked(Exception):
    pass


def _blocked(e):
    s = str(e).lower()
    return "content_policy" in s or "content_filter" in s or "safety" in s or "moderation" in s


def fake_png(path, seed, w=256, h=256):
    r, g, b = (seed * 67) % 200 + 30, (seed * 131) % 200 + 30, (seed * 29) % 200 + 30
    raw = b"".join(b"\x00" + bytes((r, g, b)) * w for _ in range(h))
    def chunk(t, data):
        return struct.pack(">I", len(data)) + t + data + struct.pack(">I", zlib.crc32(t + data))
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    path.write_bytes(png)


def generate(prompt, out, reference=None, transparent=False, size=FACE_SIZE):
    out.parent.mkdir(parents=True, exist_ok=True)
    if FAKE:
        time.sleep(0.2)
        fake_png(out, abs(hash(prompt + out.name)) % 997)
        return
    client = make_client()
    dep = deployment()
    try:
        if reference:
            # One path, or a list of paths (face first, then the chosen front view).
            refs = reference if isinstance(reference, (list, tuple)) else [reference]
            def images():
                files = [open(p, "rb") for p in refs]
                return files if len(files) > 1 else files[0]
            kw = dict(model=dep, image=images(), prompt=prompt, size=size)
            if transparent:
                try:
                    r = client.images.edit(background="transparent", **kw)
                except Exception as e:
                    if "background" not in str(e).lower():
                        raise
                    kw["image"] = images()
                    r = client.images.edit(**kw)
            else:
                r = client.images.edit(**kw)
        else:
            r = client.images.generate(model=dep, prompt=prompt, size=size, n=1)
    except Exception as e:
        if _blocked(e):
            raise Blocked("safety filter - reword the spec, no retry") from e
        raise
    out.write_bytes(base64.b64decode(r.data[0].b64_json))


def next_name(folder, stem):
    folder.mkdir(parents=True, exist_ok=True)
    k = 1
    while (folder / f"{stem}_{k}.png").exists():
        k += 1
    return folder / f"{stem}_{k}.png"


# ---------------------------------------------------------------- jobs

def run_job(title, tasks):
    """tasks: list of (label, callable). Runs them on the pool and tracks status."""
    jid = uuid.uuid4().hex[:8]
    with _lock:
        JOBS[jid] = {"id": jid, "title": title, "started": time.time(),
                     "items": [{"label": l, "status": "queued", "msg": ""} for l, _ in tasks]}

    def wrap(i, fn):
        with _lock:
            JOBS[jid]["items"][i]["status"] = "running"
        try:
            msg = fn() or ""
            st = "done"
        except Blocked as e:
            st, msg = "blocked", str(e)
        except Exception as e:  # report verbatim
            st, msg = "error", f"{type(e).__name__}: {e}"
        with _lock:
            JOBS[jid]["items"][i].update(status=st, msg=str(msg))

    for i, (_, fn) in enumerate(tasks):
        POOL.submit(wrap, i, fn)
    return jid


def start_faces(cid):
    d = load()
    e = entry(d, cid)
    prompts = face_prompts(e.get("look") or {})
    folder = proposed_dir(d, cid) / "candidates"
    tasks = []
    for i, p in enumerate(prompts, 1):
        out = next_name(folder, f"face_{i:02d}")
        out.touch()  # reserve the name
        def fn(p=p, out=out):
            try:
                generate(p, out)
            except Exception:
                out.unlink(missing_ok=True)
                raise
        tasks.append((out.name, fn))
    return run_job(f"Faces: {e['name']}", tasks)


def start_views(cid, costume_id, views, per_view):
    d = load()
    e = entry(d, cid)
    face = (e.get("looks") or {}).get("face")
    if not face or not (ROOT / face).exists():
        raise ValueError("Choose a face first; the views are generated from it.")
    cos = next(c for c in costumes_for(d, cid) if c["id"] == costume_id)
    allviews = cfg(d).get("views", {})
    # The front view sets the outfit. Every other view is built from the face plus the
    # chosen front, so all views show the same garment.
    front = ((e.get("looks") or {}).get("views") or {}).get(costume_id, {}).get("front")
    others = [v for v in views if v != "front"]
    if others and "front" in views:
        raise ValueError("Generate the front view on its own first and choose one. "
                         "The other views are built from it so the outfit matches.")
    if others and not (front and (ROOT / front).exists()):
        raise ValueError("Choose a front view for this costume first. "
                         "The other views are built from it so the outfit matches.")
    folder = proposed_dir(d, cid) / costume_id / "candidates"
    tasks = []
    for v in views:
        if v == "front":
            refs, p = ROOT / face, view_prompt(e.get("look") or {}, cos, allviews[v])
        else:
            refs = [ROOT / face, ROOT / front]
            p = view_prompt(e.get("look") or {}, cos, allviews[v], match_front=True)
        for _ in range(per_view):
            out = next_name(folder, v)
            out.touch()
            def fn(p=p, out=out, refs=refs):
                try:
                    generate(p, out, reference=refs, transparent=True, size=VIEW_SIZE)
                except Exception:
                    out.unlink(missing_ok=True)
                    raise
            tasks.append((out.name, fn))
    return run_job(f"Views: {e['name']} / {cos['name']}", tasks)


def choose_face(cid, src):
    d = load()
    srcp = (ROOT / src).resolve()
    dst = looks_dir(d, cid) / "face.png"
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(srcp, dst)
    def fn(e):
        lk = e.setdefault("looks", {})
        lk["face"] = rel(dst)
        lk["face_from"] = srcp.name
    update_entry(cid, fn)


def choose_view(cid, costume_id, view, src):
    d = load()
    srcp = (ROOT / src).resolve()
    dst = looks_dir(d, cid) / costume_id / f"{view}.png"
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(srcp, dst)
    def fn(e):
        lk = e.setdefault("looks", {})
        lk.setdefault("views", {}).setdefault(costume_id, {})[view] = rel(dst)
        lk.setdefault("views_from", {}).setdefault(costume_id, {})[view] = srcp.name
    update_entry(cid, fn)


def save_look(cid, look):
    if not isinstance(look, dict):
        raise ValueError("look must be a JSON object")
    def fn(e):
        e["look"] = look
    update_entry(cid, fn)


# ---------------------------------------------------------------- git

def git_available():
    return (ROOT / ".git").exists() and shutil.which("git") is not None


def git(*args):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    return f"$ git {' '.join(args)}\n{r.stdout}{r.stderr}".strip(), r.returncode


def git_pull():
    out, _ = git("pull", "--rebase", "--autostash")
    return out


def git_push(message):
    logs = []
    o, _ = git("add", "Previs/beatbook.json", "Previs/Looks")
    logs.append(o)
    o, rc = git("commit", "-m", message or "Looks: update chosen images")
    logs.append(o)
    if rc == 0:
        o, rc = git("pull", "--rebase", "--autostash")
        logs.append(o)
        if rc == 0:
            o, _ = git("push")
            logs.append(o)
    return "\n\n".join(logs)


# ---------------------------------------------------------------- http

def safe_file(p):
    fp = (ROOT / p).resolve()
    roots = [(ROOT / "Previs" / "Looks").resolve(), (ROOT / "Proposed" / "Looks").resolve()]
    if not any(r in fp.parents for r in roots) or fp.suffix.lower() != ".png" or not fp.is_file():
        return None
    return fp


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body)
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/":
            return self.send(200, (HERE / "index.html").read_text(encoding="utf-8"),
                             "text/html; charset=utf-8")
        if u.path == "/api/state":
            return self.send(200, state())
        if u.path == "/file":
            fp = safe_file(parse_qs(u.query).get("p", [""])[0])
            if not fp:
                return self.send(404, {"error": "not found"})
            return self.send(200, fp.read_bytes(), "image/png")
        self.send(404, {"error": "not found"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            b = json.loads(self.rfile.read(n) or b"{}")
            p = urlparse(self.path).path
            if p == "/api/faces":
                return self.send(200, {"job": start_faces(b["id"])})
            if p == "/api/views":
                return self.send(200, {"job": start_views(b["id"], b["costume"], b["views"],
                                                          int(b.get("per_view", 2)))})
            if p == "/api/choose_face":
                choose_face(b["id"], b["file"])
                return self.send(200, {"ok": True})
            if p == "/api/choose_view":
                choose_view(b["id"], b["costume"], b["view"], b["file"])
                return self.send(200, {"ok": True})
            if p == "/api/look":
                save_look(b["id"], b["look"])
                return self.send(200, {"ok": True})
            if p == "/api/git/pull":
                return self.send(200, {"log": git_pull()})
            if p == "/api/git/push":
                return self.send(200, {"log": git_push(b.get("message", ""))})
            self.send(404, {"error": "not found"})
        except Exception as e:
            self.send(400, {"error": f"{type(e).__name__}: {e}"})


def main():
    if not CATALOG.exists():
        sys.exit(f"Catalog not found at {CATALOG}. Run this from inside the Beatrice repo.")
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    url = f"http://127.0.0.1:{PORT}"
    print(f"Looks console on {url}{'  (FAKE images)' if FAKE else ''}. Ctrl+C to stop.")
    if os.environ.get("LOOKS_NO_BROWSER") != "1":
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
