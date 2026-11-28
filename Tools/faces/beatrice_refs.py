#!/usr/bin/env python3
"""
Beatrice - build on a chosen face.

Takes one image you have picked (e.g. ..\\..\\Proposed\\faces\\beatrice\\beatrice_01_1.png) and
uses it as the reference for new images of the same person: turnaround sheets,
a younger self, a relative, the character in her setting.

Uses the same environment variables as beatrice_faces.py
(AZURE_OPENAI_ENDPOINT, AZURE_IMAGE_DEPLOYMENT, AZURE_OPENAI_API_KEY).

RUN
    python beatrice_refs.py --list
    python beatrice_refs.py ..\\..\\Proposed\\faces\\beatrice\\beatrice_01_1.png turnaround face-sheet
    python beatrice_refs.py ..\\..\\Proposed\\faces\\beatrice\\beatrice_01_1.png young-1883 --takes 3
    python beatrice_refs.py ..\\..\\Proposed\\faces\\beatrice\\beatrice_01_1.png pearl-sister --takes 6
    python beatrice_refs.py ..\\..\\Proposed\\faces\\beatrice\\beatrice_01_1.png --dry-run young-1883

Results go next to the reference, in a "from_<image name>" folder.
Existing files are skipped unless you add --redo.
"""

import argparse
import base64
import sys
from pathlib import Path

from beatrice_faces import make_client  # same endpoint / key handling

KEEP = ("Keep the face from the reference image exactly: the same person, same "
        "bone structure, eyes, nose, mouth and colouring.")
FILM = "Shot on 35mm film, natural skin texture, period drama, photorealistic."

JOBS = {
    "turnaround": {
        "size": "1536x1024",
        "prompt": (
            "Character turnaround reference sheet of the person in the reference "
            f"image. {KEEP} Five full-body views side by side on a plain neutral "
            "grey background: front, three-quarter left, left profile, back, "
            "three-quarter right. Identical hairstyle and costume in every view, "
            "the same clothes as the reference, continued to full length in the "
            "correct period style. Even studio lighting, realistic photographic "
            "style, no text, no labels."
        ),
    },
    "face-sheet": {
        "size": "1536x1024",
        "prompt": (
            "Close-up face reference sheet of the person in the reference image. "
            f"{KEEP} Three head-and-shoulders views side by side on a plain dark "
            "background: front, three-quarter, and profile. Same hair, collar and "
            f"expression in each. Soft even light. {FILM} No text, no labels."
        ),
    },
    "studio": {
        "size": "1024x1536",
        "prompt": (
            f"The woman in the reference image, at work. {KEEP} Half-length, "
            "looking into the camera, in her tall white dressmaker's studio in "
            "London, 1905: easels of gown sketches behind her, a half-made white "
            "gown on a dress form, bolts of silk, cool daylight from tall windows. "
            "The same blouse and brooch, a tape measure around her neck, silver "
            f"scissors on a chatelaine at her waist. {FILM}"
        ),
    },
    "young-1883": {
        "size": "1024x1536",
        "fidelity": "low",
        "prompt": (
            "Age regression. Show the woman in the reference image as she looked "
            "twenty-five years earlier, at TWENTY YEARS OLD. Keep only her "
            "identity: the shape and colour of her eyes, her nose, her brow line, "
            "her hair colour. Change her age completely: a young woman of twenty with "
            "smooth, unlined, dewy skin, full young cheeks, a soft youthful jaw, "
            "bright eyes, full lips, no wrinkles, no grey, no sagging. She must "
            "read as twenty, not middle-aged. London 1883, a gifted, ambitious "
            "young dressmaker in her mother's workshop, a little awkward and "
            "fierce. Authentic 1880s fashion: a fitted cuirass bodice in dark wool "
            "with a small high standing collar and narrow sleeves, hair in a high "
            "knot with a short curled fringe. Front-facing head-and-shoulders, "
            f"looking into the camera, plain dark background, gaslight. {FILM}"
        ),
    },
    "mavious-portrait": {
        "size": "1024x1536",
        "prompt": (
            f"The woman in the reference image. {KEEP} An 1887 photograph: young, "
            "laughing, caught mid-spin in a half-finished silk gown with pins and "
            "tacking threads still in it, skirts flaring, in a gaslit London "
            "dressmaker's workroom. Warm, joyful, a little motion blur in the "
            "skirt. Photographed as a framed portrait a man would keep hidden in "
            "a desk drawer for twenty years: faded warm albumen print tones, "
            "slight foxing at the edges, an ornate period frame."
        ),
    },
    "mavious-hotel": {
        "size": "1024x1536",
        "prompt": (
            f"The woman in the reference image. {KEEP} Brighton, 1889: she has "
            "just come in out of the rain, soaked hair coming down, laughing, in a "
            "small hotel room with the balcony doors open on a grey sea and rain "
            "blowing in, a musical box on the sill. She wears a simple, pretty "
            "1880s day dress (not a gown) in soft rose-printed cotton, close-fitted "
            "bodice, small collar. Half-length, looking into the camera, soft grey "
            f"window light. {FILM}"
        ),
    },
    "mavious-ghost": {
        "size": "1024x1536",
        "prompt": (
            f"The woman in the reference image, returned as a ghost. {KEEP} "
            "London, Christmas Eve 1908, in a dark, candlelit dressmaker's "
            "showroom. She has just thrown back a black funeral veil. Pale and "
            "luminous, eerie but beautiful, a faint knowing smile. Long strands of "
            "pearls wound like chains about her throat and shoulders, seeming to "
            "pass in and out of her skin as if they had grown there. Snow at the "
            f"window behind her. Half-length, looking into the camera. {FILM} "
            "Not gore, not horror."
        ),
    },
    "young-1883-man": {
        "size": "1024x1536",
        "fidelity": "low",
        "prompt": (
            "Age regression. Show the man in the reference image as he looked "
            "twenty-five years earlier, at TWENTY-TWO YEARS OLD. Keep only his "
            "identity: the shape and colour of his eyes, his nose, his brow line, "
            "his natural hair colour. Change his age completely: a young man of "
            "twenty-two with smooth unlined skin, a lean youthful face, thick dark "
            "hair with no grey, no wrinkles. He must read as twenty-two, not "
            "middle-aged. London 1883, the confident heir to a tailoring house. "
            "Authentic 1880s menswear: a dark frock coat, a high stiff collar, a "
            "narrow silk tie, hair neatly parted. Front-facing head-and-shoulders, "
            f"looking into the camera, plain dark background, gaslight. {FILM}"
        ),
    },
}


def save(result, out_path):
    image = result.data[0]
    if getattr(image, "b64_json", None):
        out_path.write_bytes(base64.b64decode(image.b64_json))
    else:
        import urllib.request
        with urllib.request.urlopen(image.url) as resp:
            out_path.write_bytes(resp.read())


def edit(client, deployment, ref, prompt, size, quality, fidelity="high"):
    kwargs = dict(model=deployment, image=open(ref, "rb"), prompt=prompt,
                  size=size, n=1)
    if quality:
        kwargs["quality"] = quality
    try:
        # high = copy the reference closely; low = free to change age or person.
        return client.images.edit(**kwargs, extra_body={"input_fidelity": fidelity})
    except Exception as exc:
        if "input_fidelity" not in str(exc):
            raise
        kwargs["image"] = open(ref, "rb")
        return client.images.edit(**kwargs)


def main():
    p = argparse.ArgumentParser(description="Build new images on a chosen face.")
    p.add_argument("reference", nargs="?", help="the image you picked")
    p.add_argument("jobs", nargs="*", help="one or more job names (see --list)")
    p.add_argument("--takes", type=int, default=1, help="images per job (default 1)")
    p.add_argument("--quality", default="high", help="low/medium/high, '' for FLUX")
    p.add_argument("--redo", action="store_true", help="replace existing images")
    p.add_argument("--dry-run", action="store_true", help="print prompts only")
    p.add_argument("--list", action="store_true", help="list the jobs")
    args = p.parse_args()

    if args.list or not args.reference:
        for name, job in JOBS.items():
            print(f"{name:18} {job['size']}")
        return

    ref = Path(args.reference)
    if not ref.exists():
        sys.exit(f"Can't find {ref}")
    jobs = args.jobs or ["turnaround", "face-sheet"]
    unknown = [j for j in jobs if j not in JOBS]
    if unknown:
        sys.exit(f"Unknown job(s): {', '.join(unknown)}. Use --list.")

    out_dir = ref.parent / f"from_{ref.stem}"
    work = []
    for name in jobs:
        for take in range(1, args.takes + 1):
            out = out_dir / f"{ref.stem}_{name}_{take}.png"
            if out.exists() and not args.redo:
                continue
            work.append((name, out))

    if args.dry_run:
        for name, out in work:
            print(f"\n[{out}]\n{JOBS[name]['prompt']}")
        print(f"\n{len(work)} images would be generated from {ref}.")
        return
    if not work:
        print("Nothing to do - those images already exist. Use --redo to replace them.")
        return

    import os
    deployment = os.environ.get("AZURE_IMAGE_DEPLOYMENT")
    if not deployment:
        sys.exit("Set AZURE_IMAGE_DEPLOYMENT to your image deployment name.")
    client = make_client()
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"Generating {len(work)} images from {ref.name}...")
    for name, out in work:
        job = JOBS[name]
        try:
            save(edit(client, deployment, ref, job["prompt"], job["size"],
                      args.quality, job.get("fidelity", "high")), out)
            print(f"saved  {out}")
        except Exception as exc:
            msg = str(exc)
            if "safety system" in msg or "content_filter" in msg:
                print(f"BLOCKED {out.name}: safety filter")
            else:
                print(f"FAILED {out.name}: {msg[:250]}")
                if getattr(exc, "status_code", None) in (401, 403, 404):
                    sys.exit("Setup problem - check endpoint, deployment name and key.")
    print(f"Done. Look in {out_dir.resolve()}")


if __name__ == "__main__":
    main()
