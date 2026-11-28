#!/usr/bin/env python3
"""
synthesize.py — push SSML files to Azure Speech and build the audio.

No pip installs. No Azure CLI. Standard library only.

SETUP (once):
    Get your key and region from the Azure portal:
      your Speech resource -> "Keys and Endpoint"
      copy KEY 1, and the Location/Region (e.g. eastus, uksouth)

    Then either put them in the two lines below, or set them as
    environment variables SPEECH_KEY and SPEECH_REGION.

RUN:
    python3 synthesize.py                       # all Beatrice_13_SSML_part*.xml
    python3 synthesize.py AUDITION_C_SceneTests.xml   # just one file
    python3 synthesize.py AUDITION_*.xml        # just the auditions

OUTPUT:
    One .mp3 per input file, plus Beatrice_FULL.mp3 with everything joined.
"""

import os, sys, glob, time, re
import urllib.request, urllib.error

# ───────────────────────────── CREDENTIALS ──────────────────────────────
SPEECH_KEY    = os.environ.get("SPEECH_KEY", "")
SPEECH_REGION = os.environ.get("SPEECH_REGION", "swedencentral")

# ───────────────────────────── SETTINGS ─────────────────────────────────
# MP3 keeps files small and concatenates cleanly. Use riff-24khz-16bit-mono-pcm
# and .wav if you're taking this into Audition or Premiere.
OUTPUT_FORMAT = "audio-24khz-48kbitrate-mono-mp3"
EXTENSION     = "mp3"

# The real-time endpoint allows ~10 minutes of audio per request.
# ~4500 characters of speech is roughly 5 minutes. Safe margin.
SAFE_CHARS    = 4500

# Azure also caps an SSML document at 50 <voice> elements. Stay well under.
MAX_BLOCKS    = 40
HARD_BLOCKS   = 48            # absolute ceiling, used only to keep a cut-in together

PRICE_PER_MILLION = 16.00     # USD per 1M chars; check your region's price

JOIN_ALL      = True          # also write one combined file
COMBINED_NAME = "Beatrice_FULL"

# ────────────────────────────────────────────────────────────────────────
ENDPOINT = f"https://{SPEECH_REGION}.tts.speech.microsoft.com/cognitiveservices/v1"
HEAD_RE  = re.compile(r'^(<speak\b[^>]*>)', re.I)


def split_ssml(doc):
    """Split one SSML doc into sub-documents, each under SAFE_CHARS,
    breaking only between <voice> elements so the XML stays valid."""
    m = HEAD_RE.search(doc.strip())
    if not m:
        raise ValueError("No <speak> tag found — is this really an SSML file?")
    head = m.group(1)
    body = doc.strip()[m.end():]
    body = re.sub(r'</speak>\s*$', '', body, flags=re.I)

    blocks = re.findall(r'<voice\b.*?</voice>', body, re.S | re.I)
    if not blocks:
        return [doc]

    parts, cur, size = [], [], 0
    for b in blocks:
        # measure only the spoken text, not the markup
        spoken = len(re.sub(r'<[^>]+>', '', b))
        too_long = size + spoken > SAFE_CHARS
        too_many = len(cur) >= MAX_BLOCKS          # Azure's 50-voice-tag cap
        # a line ending "..." must share a request with the line that cuts in,
        # or the join between two MP3s puts a gap back in
        after_cut = bool(cur) and 'Tailing-exact' in cur[-1]
        if after_cut and len(cur) < HARD_BLOCKS:
            too_long = too_many = False
        if (too_long or too_many) and cur:
            parts.append(head + "\n" + "\n".join(cur) + "\n</speak>")
            cur, size = [], 0
        cur.append(b)
        size += spoken
    if cur:
        parts.append(head + "\n" + "\n".join(cur) + "\n</speak>")
    return parts


def synth(ssml, attempt=1):
    """POST one SSML document, return audio bytes."""
    req = urllib.request.Request(
        ENDPOINT,
        data=ssml.encode("utf-8"),
        headers={
            "Ocp-Apim-Subscription-Key": SPEECH_KEY,
            "Content-Type": "application/ssml+xml",
            "X-Microsoft-OutputFormat": OUTPUT_FORMAT,
            "User-Agent": "beatrice-tts",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:400]
        if e.code == 429 and attempt <= 5:       # throttled — back off
            wait = 4 * attempt
            print(f"      throttled; waiting {wait}s...")
            time.sleep(wait)
            return synth(ssml, attempt + 1)
        if e.code == 401:
            sys.exit("\n  AUTH FAILED (401). Your key or region is wrong.\n"
                     "  Check Azure portal -> Speech resource -> Keys and Endpoint.\n")
        if e.code == 400:
            sys.exit(f"\n  BAD REQUEST (400). Usually an unavailable voice for your\n"
                     f"  region, or malformed SSML.\n  Azure said: {detail}\n")
        sys.exit(f"\n  HTTP {e.code}: {detail}\n")
    except urllib.error.URLError as e:
        sys.exit(f"\n  Could not reach Azure: {e.reason}\n"
                 f"  Check SPEECH_REGION (currently '{SPEECH_REGION}').\n")


def main():
    if not SPEECH_KEY:
        sys.exit("\n  No key set.\n"
                 "  Set the SPEECH_KEY environment variable (never put the key in this file):\n\n"
                 '    export SPEECH_KEY="your-key"      (Mac/Linux)\n'
                 '    $env:SPEECH_KEY="your-key"        (Windows PowerShell)\n')

    pats = sys.argv[1:] or ["Beatrice_*_SSML_part*.xml"]
    files = sorted({f for p in pats for f in glob.glob(p)})
    if not files:
        sys.exit(f"\n  No files matched: {' '.join(pats)}\n"
                 f"  Are you in the right folder?\n")

    print(f"\n  Region: {SPEECH_REGION}   Files: {len(files)}\n")
    all_audio, total_chars = [], 0

    for n, path in enumerate(files, 1):
        doc = open(path, encoding="utf-8").read()
        chunks = split_ssml(doc)
        spoken = len(re.sub(r'<[^>]+>', '', doc))
        total_chars += spoken
        print(f"  [{n}/{len(files)}] {path}  ({spoken:,} spoken chars, "
              f"{len(chunks)} request{'s' if len(chunks) > 1 else ''})")

        audio = b""
        for i, c in enumerate(chunks, 1):
            print(f"      request {i}/{len(chunks)} ...", end="", flush=True)
            audio += synth(c)
            print(" ok")
            time.sleep(0.4)          # be polite to the service

        out = os.path.splitext(path)[0] + "." + EXTENSION
        open(out, "wb").write(audio)
        all_audio.append(audio)
        print(f"      -> {out}  ({len(audio)/1_048_576:.1f} MB)\n")

    if JOIN_ALL and len(all_audio) > 1:
        combined = COMBINED_NAME + "." + EXTENSION
        open(combined, "wb").write(b"".join(all_audio))
        print(f"  JOINED -> {combined}  "
              f"({sum(len(a) for a in all_audio)/1_048_576:.1f} MB)")

    print(f"\n  Done. ~{total_chars:,} characters synthesized "
          f"(~${total_chars/1_000_000*PRICE_PER_MILLION:.2f}).\n")


if __name__ == "__main__":
    main()