# Beatrice - Unreal previs project

This is previs for "Beatrice" (working title "The Instigators: Beatrice"), a period screenplay
by Jeff Adkins. You drive the Unreal Editor through the `unreal-mcp` server. The aim is blocking,
staging and camera for the director and actors. Nothing here is final pixels.

Jeff is the director, writer and only user. He is technical (enterprise architect) but new to
Unreal, so explain Unreal-specific choices briefly when you make them.

## The film in one paragraph

London, Edwardian era. Beatrice McScrooge (late 40s) is a court dressmaker who signs her name on
other women's designs. Three ghosts, Patsy, Percella and Felicity (Fashion Past, Present and
Future), are sent to make her change before the corset-free dress, and the women who would make
it, are lost. Durand Fenwick (late 40s), a textile merchant who chairs the Royal Society of
Tailors and Haberdashers, is her antagonist and her dead partner Mavious's fiance. It is a
Christmas Carol inversion about credit and authorship.

## Period and look

- London, late 1907 to Christmas Eve 1908. Edwardian, not Victorian: S-bend corsets, electric
  light in good offices alongside gas and candles, carriages and early motor cars outside.
- (The script dating is still being settled. Don't add anything that pins an exact year, such as
  dated calendars or newspapers.)
- Use British spelling in names, notes and labels: colour, grey, centre, programme.
- The ghosts are visible only to the audience (and to Beatrice once she is "haunted"). Durand
  never sees, hears or reacts to them. Their faces are glazed porcelain with fine cracks and green
  glass eyes. They wear the clothes of whatever era they're in, so in 1907-08 they're Edwardian.

## Sets

### FenwickOffice (first set)
Durand Fenwick's private office in his family textile house. Three generations of Fenwicks, never
redecorated. "Nothing in the room was made for comfort."

- Size: 7 m x 9 m x 4 m ceiling (700 x 900 x 400 cm).
- Scripted, so required:
  - Carved desk with a chair behind it. The desk has a **locked lower drawer** holding a framed
    portrait of Mavious, champagne, three glasses, and a stack of purple envelopes.
  - Persian rug: a stone lands on it in scene B.
  - Bolts of sample cloth standing upright along the walls "like men waiting to be seen".
  - A couch where Durand sits with his production manager at the start of scene A.
  - **A window** that Durand turns to and stands at. In scene B, a stone goes through it.
  - A wall **mirror** that fogs from the inside at the end of scene A. It must be visible in a
    shot that also shows the desk.
  - A **candle** on or near the desk. Durand holds the envelopes to it.
  - Wood panelling. The ghosts enter *through the panelling*, so mark one panel as GHOST_ENTRY.
  - A door to the outer office. Staff leave through it in both scenes.
- Period dressing allowed if it isn't scripted: fireplace and mantel, ledgers, pattern books,
  cloth swatches, gasolier or early electric fittings, a framed charter, a drinks tray.
- Avoid: telephones (unless Jeff asks), anything modern, anything that looks comfortable.

Scenes in this set:

**A - Opening confrontation** (Christmas Eve, morning). Beatrice pushes in past an assistant.
Durand gets up from the couch. ARTHUR and the production manager leave. Beatrice and Durand argue
about the stolen clients and Mavious. She threatens to call in his note and goes. Alone, Durand
opens the drawer, toasts the portrait, nearly burns the envelopes, pinches the flame out and puts
them back. The mirror fogs. The ghosts watch the whole scene unseen. Felicity asks "Why three
glasses?" and watches Durand's fingers.

**B - The stones** (the following spring, the same day the shop window is smashed; daytime).
Beatrice storms in carrying two stones, one with Tristanna's blood on it. She orders Durand's
staff out and throws the clean stone through the window. They argue over the magistrates' order
on the desk. The bloody stone drops onto the Persian rug. She sits in his chair without noticing,
then walks out. The ghosts probably follow her in (they step through a door at the end of the
scene before). Confirm with Jeff before blocking them.

So the set needs two states: window intact (A) and window broken (B). Build B's broken window as a
separate, switchable actor. Don't edit A's window.

### WhiteRoom (next)
The white presentation room in Beatrice's shop: mirrors on three walls, a skylight over the
centre, a ballgown on a stand under it, a ribboned tree by the couch, and a workers' door papered
to vanish into the wall. Not started. Don't build it until Jeff asks.

## Cast stand-ins

Use mannequins or capsules, one actor per character, labelled with the character name. Placeholder
heights (to be confirmed by Jeff):

| Actor label | Character | Height |
|---|---|---|
| SI_Beatrice | Beatrice McScrooge | 168 cm |
| SI_Durand | Durand Fenwick | 183 cm |
| SI_Patsy, SI_Percella, SI_Felicity | the ghosts | 165 cm |
| SI_Arthur | Durand's assistant | 175 cm |
| SI_ProdManager | Durand's production manager | 175 cm |

- Put the three ghosts in a folder or layer called `Ghosts` so they can be hidden in one action.
- Give stand-ins a visible facing direction (a nose, arrow or cone) so eyelines can be read from
  above.
- MetaHumans will replace these later. Keep the stand-ins in place and don't delete them when that
  happens.

## Previs rules

1. **Units and axes:** centimetres, Z up, floor at Z = 0. Place props at real-world scale.
2. **Wild walls:** each wall, the ceiling and the window are separate actors, so any of them can be
   hidden for a shot without changing the room.
3. **Naming:** Use Unreal prefixes: `SM_` static mesh, `M_`/`MI_` materials, `BP_` blueprints,
   `LS_` level sequences, `CAM_` cameras, `SI_` stand-ins. Name set dressing by what it is
   (`SM_Desk_Fenwick`), not `Cube12`.
4. **Folders:** content lives under `/Game/Beatrice/`:
   `Sets/<SetName>/`, `Characters/`, `Props/`, `Cinematics/<SetName>/`, `Materials/`.
   Don't write outside `/Game/Beatrice/` without asking.
5. **Greybox materials:** flat neutral grey for architecture, one muted colour per character so
   people can be told apart in thumbnails, and red for anything that is a story beat (the drawer,
   the window, the mirror, the candle, the stones, the order).
6. **Cameras:** CineCameraActor only. Name them `CAM_<Scene>_<Shot>_<Type>`, for example
   `CAM_A_010_Wide`. Use real lens values (spherical primes 18-135 mm) and a consistent filmback.
   Aspect ratio is TBD; use 2.39:1 until Jeff decides. Put cameras at believable heights (eye
   level is about 150-165 cm) unless the shot calls for something else.
7. **Sequencer:** one Level Sequence per scene (`LS_FenwickOffice_A`, `LS_FenwickOffice_B`), with
   shots as sub-sequences on a Camera Cut track. Use real time at 24 fps.
8. **Lighting:** one key from the window (morning in A, daylight in B), plus fill. Use Lumen if
   the GPU handles it. Previs readability comes before beauty. The graphics card is not yet
   confirmed, so stay modest until Jeff reports it.
9. **Story first:** if a placement contradicts the scene description above, flag it. Don't
   silently "fix" the story to fit the set.

## Beat book (source of truth for blocking)

`Previs/beatbook.json` holds every scene's beats, marks, blocking notation and paths, plus
the component catalog (characters, extras, wardrobe, set pieces, dressing, props, effects,
lighting). Treat it as the source of truth:

- Key stand-ins in Sequencer from a scene's `beats[].moves` and `beats[].paths`. Marks are in
  the set's `marks` plus the scene's own `marks`; facing is world degrees (actor yaw =
  facing - 90 for the UE mannequin).
- When you build or replace a component, find it in `catalog` by `id` and say which actor or
  asset now represents it. Don't change the file's beats, action or catalog entries unless
  Jeff asks; report mismatches instead.
- `Previs/beatbook.html` is a viewer: open it in a browser and use "Open a beatbook file" to
  load the JSON.

## How to work with the editor (MCP)

- The `unreal-mcp` server runs at http://127.0.0.1:8000/mcp with Tool Search on, so tools are
  reached through its gateway tools. Discover what's available before assuming a tool exists.
- Read the level before changing it. After each batch of changes, read it back and report what
  changed: actor labels, locations and rotations in cm and degrees.
- Work in small batches (roughly one wall, one prop group or one camera at a time) and save the
  level after each batch.
- **Ask first** before you: delete actors or assets; change Project Settings, plugins or engine
  config; rename or move existing assets; start a long build (lighting, shaders, packaging).
- If an MCP call fails, report the error verbatim and stop. Don't retry in a loop.
- Version control: Jeff commits to Git (LFS, Azure DevOps). Don't commit, push or change
  `.gitattributes` or `.gitignore` unless he asks.

## Machine

i9-12900K, 64 GB RAM, Windows 11, Unreal Engine 5.8. GPU: TBD.
Project path: `C:\Users\jeffa\Documents\Unreal Projects\Beatrice`
