# Beatrice (The Instigators) — Unreal previs

Private repo for the Unreal Engine previs of *Beatrice*. Large files go through Git LFS.

- `Previs/beatbook.json` — the Beat Book: blocking, coverage, and the **catalog**, which is the
  source of truth for every component, including character looks.
- `Previs/Looks/` — chosen character images, filed by catalog id.
- `Tools/looks_console/` — the local web page for generating and choosing looks.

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
- Candidate images (`Previs/Looks/**/candidates/`) are never committed; they stay on the
  machine that generated them. Only chosen images travel.
