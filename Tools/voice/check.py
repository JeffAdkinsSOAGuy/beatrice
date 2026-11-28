import os, urllib.request, urllib.error

KEY    = "PASTE_YOUR_KEY_HERE"
REGION = "swedencentral"

print(f"Key length: {len(KEY)}  starts '{KEY[:4]}'  ends '{KEY[-4:]}'")
print(f"Has whitespace: {KEY != KEY.strip()}")
print(f"Region: '{REGION}'\n")

url = f"https://{REGION}.tts.speech.microsoft.com/cognitiveservices/voices/list"
req = urllib.request.Request(url, headers={"Ocp-Apim-Subscription-Key": KEY.strip()})
try:
    with urllib.request.urlopen(req, timeout=30) as r:
        import json
        v = json.loads(r.read())
        gb = [x["ShortName"] for x in v if x["ShortName"].startswith("en-GB")]
        print(f"SUCCESS. {len(v)} voices available.")
        print(f"en-GB voices here: {len(gb)}")
        for n in sorted(gb): print("  ", n)
except urllib.error.HTTPError as e:
    print(f"FAILED {e.code}: {e.read().decode()[:300]}")