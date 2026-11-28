# Beatrice (The Instigators) — Unreal previs

Private repo for the Unreal Engine previs of *Beatrice*. Large files go through Git LFS.

| Folder | Committed? | What |
|---|---|---|
| `Script/drafts/` | yes | Every draft exported from Celtx, `Beatrice_23b` to `Beatrice_33d` (current). Celtx is the master; add each new export here under its version name. |
| `Script/audio/` | yes (LFS) | The combined table read for the current draft (`Beatrice_33d_FULL.mp3`). |
| `Script/celtx/` | yes | Celtx catalog CSV exports and the CSVs we import into Celtx. |
| `Previs/beatbook.json` | yes | The Beat Book: blocking, coverage, and the **catalog** (every component, including character looks). |
| `Previs/Looks/` | yes (LFS) | Chosen character images only, filed by catalog id. |
| `Tools/looks_console/` | yes | Local web page for generating and choosing looks. |
| `Tools/faces/` | yes | `beatrice_faces.py`, `beatrice_refs.py`: the original face scripts. |
| `Tools/script_compare/` | yes | `fountain_compare.py`: compares two drafts (`python Tools/script_compare/fountain_compare.py 33 33d --open`). Scenes are matched by content, so renamed and moved scenes are recognised. The HTML report goes to `Proposed/reports/`. |
| `Tools/voice/` | yes | `fountain_to_ssml.py`, `synthesize.py`, voice checks. Run them from the draft's folder in `Proposed/voice/`. Keys come from `SPEECH_KEY` / `SPEECH_REGION`, never from the code. |
| `Proposed/` | **no** | Everything generated but not chosen, kept on this machine only: `faces/`, `Looks/` (console candidates), `voice/<draft>/` (SSML parts and MP3s), `reports/` (compare reports). |
| `Content/`, `Config/` | yes | The Unreal project. |

## One-time setup

### Main machine (Unreal)

Close the Unreal editor first.

1. Install Git and Git LFS, then run `git lfs install` once.
2. On GitHub, create an **empty private** repository, e.g. `JeffAdkinsSOAGuy/beatrice`
   (no README, no .gitignore — this folder has them).
3. In this folder (PowerShell):

   ```powershell
   git init -b main
   git add .gitattributes .gitignore
   git commit -m "LFS and ignore rules"
   git add .
   git status            # check: no DerivedDataCache, Intermediate, Binaries or Saved/Logs
   git commit -m "Beatrice previs: initial import"
   git remote add origin https://github.com/JeffAdkinsSOAGuy/beatrice.git
   git push -u origin main
   ```

   GitHub's free LFS allowance is small and an Unreal project outgrows it quickly; expect to
   need an LFS data pack. Check GitHub's current pricing before the first big push.

### Image machine (Looks console only)

This machine only needs `Previs/` and `Tools/`, not the Unreal content.

```powershell
$env:GIT_LFS_SKIP_SMUDGE = "1"
git clone https://github.com/JeffAdkinsSOAGuy/beatrice.git
cd beatrice
Remove-Item Env:GIT_LFS_SKIP_SMUDGE
git config lfs.fetchinclude "Previs/**"
git lfs pull
pip install openai azure-identity
```

Set the same Azure variables `beatrice_faces.py` uses (`AZURE_OPENAI_ENDPOINT`,
`AZURE_IMAGE_DEPLOYMENT`, and `AZURE_OPENAI_API_KEY` or `az login`), then:

```powershell
python Tools/looks_console/looks_console.py
```

## Keeping in sync

- **Pull before you start, push when you finish**, on either machine.
- The Looks console has **Pull** and **Commit & push choices** buttons. It only commits
  `Previs/beatbook.json` and `Previs/Looks/`.
- On the main machine, commit Beat Book and Unreal changes as you go:
  `git pull --rebase` → `git add -A` → `git commit -m "..."` → `git push`.
- Unreal `.uasset`/`.umap` files are binary and can't be merged. Only edit maps and assets on
  the main machine.
- Anything in `Proposed/` (candidate images, voice WIP, old drafts) is never committed; it
  stays on the machine that generated it. Only chosen images and the current combined
  audio travel.
