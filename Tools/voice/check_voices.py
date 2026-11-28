#!/usr/bin/env python3
"""
check_voices.py — list the voices your region actually has,
and validate every voice used in your SSML files.

RUN:
    python check_voices.py
"""
import os, re, glob, json, sys
import urllib.request, urllib.error

SPEECH_KEY    = os.environ.get("SPEECH_KEY", "")
SPEECH_REGION = os.environ.get("SPEECH_REGION", "swedencentral")
if not SPEECH_KEY:
    sys.exit("Set the SPEECH_KEY environment variable first.")

url = f"https://{SPEECH_REGION}.tts.speech.microsoft.com/cognitiveservices/voices/list"
req = urllib.request.Request(url, headers={"Ocp-Apim-Subscription-Key": SPEECH_KEY.strip()})

try:
    with urllib.request.urlopen(req, timeout=60) as r:
        voices = json.loads(r.read())
except urllib.error.HTTPError as e:
    sys.exit(f"FAILED {e.code}: {e.read().decode()[:300]}")

available = {v["ShortName"] for v in voices}
print(f"\n  Region '{SPEECH_REGION}' has {len(available)} voices total.\n")

# What we care about
for loc in ("en-GB", "en-IE", "en-US", "fr-FR"):
    got = sorted(v for v in available if v.startswith(loc))
    print(f"  {loc}  ({len(got)}):")
    for g in got:
        print(f"      {g}")
    print()

# Validate everything used in the SSML files
used = set()
for f in glob.glob("*.xml"):
    for m in re.finditer(r'<voice name="([^"]+)"', open(f, encoding="utf-8").read()):
        used.add(m.group(1))

print(f"  Voices referenced in your SSML: {len(used)}")
bad = sorted(v for v in used if v not in available)
if bad:
    print(f"\n  *** NOT AVAILABLE IN THIS REGION ***")
    for b in bad:
        print(f"      {b}")
    print(f"\n  Fix these in the CAST dictionary in fountain_to_ssml.py,")
    print(f"  then rerun:  python fountain_to_ssml.py Beatrice_13.fountain\n")
else:
    print("  All referenced voices are available. The 400 is something else.\n")