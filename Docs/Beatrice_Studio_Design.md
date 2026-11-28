# Beatrice Studio: design

Draft 1, 2026-11-28. For Jeff to mark up. Nothing here is built yet except where it says so.

## 1. What it is

One local web app for the whole of *Beatrice*, from script to previs to the business of getting
it made. It grows module by module as the work needs it. Every module sits on the same
backbone (script, scenes, beats, catalog, people) and uses the same way of changing things:
you ask in plain English, the model proposes specific changes, you accept or reject each one.

It replaces the separate tools (looks console, face scripts, compare, voice) with one place, and
grows out of the looks console, which already does the hardest part (generate, choose, commit).

## 2. Rules it lives by

1. **Jeff decides.** The model proposes; nothing is written until you accept it. Differences
   between Celtx and the Studio are reported and you rule; then every side conforms.
2. **Celtx is the master for the script.** The Studio reads Celtx's .fountain exports and never
   edits the script itself. Script changes from Claude go into Celtx as a .fountain import.
3. **Everything is tied to where it appears.** Every item knows its scenes and beats; every
   scene knows everything it needs.
4. **People's details stay private.** Names, emails, phone numbers, agents, fees and
   correspondence for actors, lawyers and anyone else stay on this machine, never in GitHub.
5. **Period and spelling.** Edwardian London; British spelling in everything the Studio writes.

## 3. The backbone

```
Draft (Celtx export) ──► Scene ──► Beat
                           │         │
                           └─ uses ──┴──► Item  (character, wardrobe, set/room, prop, dressing, FX, lighting)
                                           │
                                           ├─ description            (prompt-editable)
                                           ├─ design: concept images (generate → choose)
                                           ├─ previs: Unreal spec    (asset, folder, size, materials, states)
                                           ├─ Celtx: department, scene numbers
                                           └─ status per phase
Person (private) ── role ──► Character / Legal / Crew
```

### Scenes keep their identity across drafts
Celtx exports have no scene numbers and scenes move, merge and get cut. Each scene gets a stable
id the first time it's seen (for example `sc.fenwick_office_a`). When a new draft arrives, the
compare tool's content matching carries every id forward and reports what's new, cut or moved;
you confirm, and links from items and beats follow automatically. Scene *numbers* are just the
order in the current draft.

### Items
One entry per thing that has to exist on screen, with **states** where it changes: the Legacy
Dress (half-made, finished, in ribbons, remade), the Fenwick window (intact, broken). Each state
lists the scenes it appears in.

### Status per phase
`needed → described → designed → in Unreal → approved`, tracked separately for each item, so
"what's not designed yet for scene 6?" has an answer.

### Where the data lives
- `Previs/beatbook.json` stays the shared file for scenes, beats and the catalog (the Unreal side
  reads it). It will grow to several MB as scenes are blocked, so at some point it should split
  into one file per scene and one per catalog section. Not yet.
- The scene registry in `Script/scenes.json`; new module data (legal checklist, casting roles,
  read-through sessions) in `Data/` in the story repo, as JSON, committed.
- **Private data** (people, contacts, correspondence) in `Private/`, git-ignored like `Proposed/`,
  with a backup you choose.
- Generated candidates stay in `Proposed/` (local), chosen ones committed, as now.

## 4. Changing things by prompt

Every module has an **Ask** box.

1. You type the request.
2. The Studio sends the model only what's relevant: the items or scenes involved, those scenes'
   text from the current draft, and the project rules (period, spelling, naming, "Jeff decides").
3. The model returns a **change set**: specific edits, each with a one-line reason. Structured
   output, so every change set can be checked before you see it (ids exist, marks exist,
   clearance and facing rules for blocking, valid departments for Celtx).
4. You see each change before and after and accept or reject it.
5. Accepted changes are written; commit is one more click.

Some requests produce documents instead of edits (an email draft, a casting breakdown, a
clearance list). Those open as a draft you can edit and save.

### Models
- **Text and edits:** Claude Opus 5.5 on **Azure Foundry**. Your `ai-allo` resource currently has
  only `claude-haiku-4-5`; deploy `claude-opus-5-5` there (or in another Foundry resource) and the
  Studio signs in with your Azure login, as the image tools do.
- **Images:** `gpt-image-2` on `jma0426`, as now.
- **Voice:** Azure Speech, as now (`SPEECH_KEY` in the environment).

## 5. Modules

### 5.1 Script (partly built)
- Drafts: add a Celtx export, list versions, see what's current. *(built: `Script/drafts/`)*
- Compare any two drafts: scene map, changed lines, lines per character. *(built:
  `fountain_compare.py`)*
- Carry scene ids forward to a new draft (section 3).
- Table read audio: draft → SSML → MP3, keep the combined file. *(built: `Tools/voice`)*
- Ask: *"What changed for Mary between 32d and 33d?"* · *"Which scenes got longer?"*

### 5.2 Breakdown & Design (partly built)
- Per scene: who, what they wear, props, set, FX, lighting, with each item's status.
- Per item: description, states, scenes and beats, concept images (generate → choose), Celtx
  department. Characters' looks are one kind of item. *(Looks: built)*
- Celtx sync: catalog CSV in and out; differences reported, you rule. *(CSV format known; test
  import pending)*
- Ask: *"Describe the White Room from scenes 5–7."* · *"Add Young Beatrice's mourning dress for
  scene 14."* · *"Which items in scene 6 have no design yet?"*

### 5.3 Previs
- Beat book: beats, marks, moves, paths per scene, checked against the conventions (clearance,
  facing, pace).
- Unreal properties per item: asset name, folder, real-world size, materials, greybox colour,
  states, which actor represents it.
- A manifest per set that the Claude on Render builds from through the Unreal MCP server, and
  reports back against (which actor now represents which item).
- Review stills from Render attached to the beats they show.
- Ask: *"Block scene 43 from the script; the ghosts follow her in."* · *"Durand should reach the
  window before 'tainted'."*

### 5.4 Legal: ready to shop, and a lawyer to shop it
The Studio prepares material and tracks the work; the legal judgements are the lawyer's.

- **Readiness checklist** (status, date, documents):
  - Copyright registration of the script, and WGA registration if wanted, before it goes out.
  - Chain of title: what the script is based on. *A Christmas Carol* (1843) is public domain;
    the lawyer should confirm nothing else is drawn on.
  - **Title search** for *Beatrice* / *The Instigators: Beatrice*.
  - **Clearance list**, generated from the script and kept current with each draft: every real
    person, place, organisation, event, song, quotation and brand, with the scenes it appears
    in. From v33d, for example: Millicent Fawcett; Princess Helena; Devonshire House; Euston
    Station; the Royal Society (fictional? confirm); "God bless us, every one"; the 1920s song in
    the speakeasy. The lawyer (or a clearance service) decides what needs clearing or changing.
  - Anything the lawyer asks for, added as it comes.
- **Finding the lawyer**: candidates (firm, focus, UK/US, independent film, whether they shop
  scripts, how found), an outreach log (contacted, reply, next step), and notes from calls.
  *Private.*
- **Shopping, once someone takes it on**: where it's been sent, by whom, responses, follow-ups.
  *Private.*
- Ask: *"Draft a first-contact email: what the project is and what I need."* · *"Update the
  clearance list for 34 and show what's new."*

### 5.5 Casting & read-through
- **Roles**, generated from the script and catalog: character, age range, description, scenes,
  line and word counts, doubling options (one actor, several small parts). Edited by you.
- **Casting calls**: breakdown text per role, where it was posted, dates.
- **Candidates and auditions** *(private)*: who submitted for what, self-tapes, audition sides,
  callbacks, notes, decision.
- **Sides**, generated from the current draft: a role's scenes and lines for auditions or for a
  read-through actor.
- **Read-through sessions**: date, in person or online (open), who reads what, parts filled by
  the synthesized voice when nobody is cast, and notes captured per scene and line, linked back
  to the script for the next draft.
- Ask: *"Write the casting breakdown for Mary."* · *"Sides for Percella's audition: two
  contrasting scenes."* · *"Who's reading what on the 12th?"*

### 5.6 Later
Added as the work needs them. The backbone and the Ask box are shared, so a new module is mostly
its own data and pages.

## 6. Build order (proposed)

1. **Backbone**: scene ids across drafts, items with states and scene links, the Ask box with
   change sets, Foundry connection. Move the looks console in as the first page.
2. **Breakdown & Design** for one set end to end: the White Room (scenes 5–7).
3. **Legal readiness**: the checklist and the clearance list from v33d.
4. **Casting**: roles and breakdowns from the script.
5. **Previs**: Unreal properties and the manifest (after the repo split, on Render).
6. Read-through sessions, lawyer search tracking, Celtx sync in the app.

## 7. Open questions for Jeff

1. The build order: is Legal readiness more urgent than Design? (The clearance list is quick.)
2. Where should the private data be backed up (OneDrive, an external drive, an encrypted file)?
3. Read-through: in person or online, decide later; the module works either way. Any target date?
4. Celtx: should casting and the schedule live in Celtx or the Studio?
5. Repo split: still wanted now, or once Previs starts?
