# Looks console

Builds character looks from the catalog in `Previs/beatbook.json`.

```powershell
python Tools/looks_console/looks_console.py
```

It opens http://127.0.0.1:8770. Set `LOOKS_FAKE=1` to try it without calling Azure.

## The flow, per character

1. **Spec** — edit the entry's `look` and save it to the catalog:
   - `prompt`: the headshot prompt, with `[FACE]` where the variation line goes
   - `faces`: the variation lines (one candidate per line)
   - `figure`: body, height, posture, hair; for the ghosts, the porcelain face
   - `default_costume`: used when no wardrobe entry applies
2. **Face** — generate candidates (saved to `Proposed/Looks/<id>/candidates/`, local only),
   click one to choose it. It's copied to
   `Previs/Looks/<id>/face.png` and recorded in `looks.face`.
3. **Cut-outs** — pick a costume (the wardrobe entries whose `look.wearer` lists this
   character, or the default). Generate the **front** view first from the chosen face and
   click one. Then generate the other views: each is built from the face plus the chosen
   front, so every view shows the same outfit. Click one per view.
   Write `look.costume` as a visual description (colour, fabric, cut, trim, accessories),
   ending with an `Avoid:` list for period mistakes; a production note alone lets the
   model invent a different garment each time.
   They're copied to `Previs/Looks/<id>/<costume>/<view>.png` and recorded in
   `looks.views[<costume>][<view>]`. Views are full-body on a transparent background;
   `profile_right` is `profile_left` mirrored.
4. **Commit & push choices.**

Wardrobe text lives on the wardrobe entries (`look.costume`, `look.era`). Change it there and
regenerate.

Safety-filter blocks are shown as `blocked` and never retried: reword the spec instead (see the
wording that worked in `beatrice_faces.py`: no explicit ages for young characters, and "a grown
woman's face with mature adult bone structure" for the porcelain ghosts).

## Environment

| Variable | |
|---|---|
| `AZURE_OPENAI_ENDPOINT` | base address only, e.g. `https://jma0426.services.ai.azure.com` |
| `AZURE_IMAGE_DEPLOYMENT` | deployment name, case-sensitive |
| `AZURE_OPENAI_API_KEY` | optional; otherwise Entra ID via `az login` |
| `LOOKS_FAKE=1` | placeholder images, no Azure calls |
| `LOOKS_PORT`, `LOOKS_WORKERS` | default 8770 and 3 |
