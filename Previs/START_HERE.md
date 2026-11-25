# Start here: Beatrice previs (for Claude working in the Unreal Editor)

You are driving the Unreal Editor for Jeff's film "Beatrice" through the Unreal MCP server.
This file tells you what to read and how to work. Follow it before doing anything in the editor.

## 1. Read these first

1. `CLAUDE.md` (project root): the film, the period, the ghosts' rules, the set, the previs
   rules, naming, folders, and what needs Jeff's permission. It applies to you in full.
2. `Previs/beatbook.json`: the source of truth for blocking. It holds:
   - `sets[]`: the set's bounds, plan and named marks (cm).
   - `cast[]`: character codes (BEA, DUR, PAT, PER, FEL, ART, MGR) and colours.
   - `scenes[]`: each scene's `marks`, `start` positions and `beats[]`. Each beat has
     `t` (start time), `action` (what is seen), `moves` (timed blocking notation),
     `paths` (who walks through which marks), `exits`, and `uses` (catalog ids).
   - `catalog[]`: every component to be built, with an `id`, `category`, `build` and `status`.
   - `vocabulary[]`: what each notation verb means.
3. `Previs/Blocking_FenwickOffice_A.md`: the longer write-up of scene A's blocking.

## 2. Conventions

- Units are centimetres, floor at Z 0, Unreal world axes. X runs east (door wall, +) to west
  (window wall, -); Y runs north (couch, +) to south (-).
- A scene's marks are the set's `marks` merged with the scene's own `marks`.
- **Facing** is the direction a character looks, in world degrees: 0 east, 90 north,
  180 west, -90 south. For the UE mannequin stand-ins, **actor yaw = facing - 90**.
- Stand-ins are the actors `SI_<Name>` already in the FenwickOffice level (SI_Beatrice,
  SI_Durand, SI_Patsy, SI_Percella, SI_Felicity, SI_Arthur, SI_ProdManager).
- Times in `moves` are m:ss from the start of the scene. Sequencer runs at 24 fps.

## 3. The job: key a scene in Sequencer

For the scene Jeff names (for example `fenwick_a`):

1. Create or open `LS_FenwickOffice_A` (or `_B`) at 24 fps, under
   `/Game/Beatrice/Cinematics/FenwickOffice/`.
2. Add every stand-in in the scene's `cast` with a transform track.
3. At frame 0, place each character at their `start` mark. Characters not in `start` are
   hidden until they `ENTER`.
4. **Beat markers.** At each beat's `t`, add a Sequencer marked frame labelled with the scene
   letter, beat number and title, for example `BEAT A01 The watchers arrive`. Colour it by the
   beat's `power`: B (Beatrice) #d85a30, D (Durand) #6a5fd0, G (ghosts) #1d9e75. These match
   the beat book's chart, so the timeline shows which beat you're in.
   The MCP server may not be able to set a marked frame's label or colour. If not, use the
   first of these that works, and say which:
   a. A Shot track with one section per beat, each an empty sub-sequence named
      `A01_TheWatchersArrive` and spanning that beat's time, so the name shows on the bar.
   b. Unlabelled marked frames at each beat start, plus a table in
      `Previs/Markers_<Level>_<Scene>.md` giving each one's beat number and title, so Jeff can
      type the labels in by double-clicking them. Keep beat markers in a separate table from the
      action markers.
   Frame = seconds x 24. The beat book page's clock uses the same times, so its playhead and
   the Sequencer playhead can be read against each other.
5. Walk through the beats in order. For each line in `moves`:
   - `CROSS a > b > c`: key the actor at each mark, spreading the time by distance. Use the
     line's time as the departure. Pace: slow about 0.8 m/s, measured about 1.1 m/s, brisk
     about 1.5 m/s.
   - `STOP`, `HOLD`: key the position again so the actor stays put.
   - `TURN n` or `facing n`: key the yaw (facing - 90) over about half a second.
   - `TURN to WHO` / `LOOK WHO`: work out the facing toward that character's current position.
   - `ENTER door > X`: unhide at the door mark and cross to X. `PASS THROUGH`: the same, from
     the panel or mirror.
   - `EXIT`: cross to the door or mirror, then hide.
   - `RISE`, `SIT`, `LEAN`, `REACH`, `HANDLE`, `PLACE`: no animation yet. Add a grey marked
     frame at that time labelled with the code and the line's text (for example
     `DUR HANDLE drawer (open)`), so the actions can be animated later.
   - `FX` lines: the same, labelled `FX ...`.
6. **Cameras, only when Jeff asks.** The blocking is camera-free; the camera plan is the
   scene's `coverage` block in `beatbook.json`:
   - `lines`: for each range of beats, the camera side (a mark, `side`). Every camera for those
     beats stays on that side of the action. The ghosts stand on that side, so they stay out
     of two-shots and over-the-shoulders.
   - `setups`: one CineCameraActor per setup, named `CAM_<Scene>_<id>_<Name>` (for example
     `CAM_A_050_OverBeatriceOntoDurand`), filmback 23.76 x 9.94 mm, lens as given. Setups that
     name an existing `camera` reuse it. Placement by `type`:
     - `fixed`: `pos` (cm, Z is height) and `yaw`/`pitch`, or aimed at `look`.
     - `two_shot`: `dist` cm from the midpoint of the two characters, toward the camera side,
       aimed at the midpoint.
     - `ots`: `behind` cm behind the `over` character (away from `onto`) and `offset` cm to the
       camera side, aimed at `onto`, at eye height (about 160 cm).
     - `single`: `dist` cm from the character, on the eyeline toward `toward`, swung 35 degrees
       toward the camera side so the other actor is cleared, aimed at the character's face.
     - `follow`: `dist` cm from the character toward the camera side, travelling with them.
     - `fixed_on`: between the named characters and the action, looking back at them.
     - `insert`: close on the prop at the time it is handled; place by eye.
     Rule-based setups move with the blocking: key the camera's transform at each beat it is used
     in, from the characters' positions in that beat.
   - `cut`: the shot order for each beat. For a first cut, put the shots on a Camera Cut track
     in that order, splitting each beat's time between its shots (give singles and inserts at
     least 2 s). Jeff will retime it.
   The beat book page shows each beat's cameras on the floor plan, computed the same way.
7. Save. Report anything that didn't fit: a mark inside furniture, two characters on the same
   spot at the same time, a path through a wall, a timing that is too short for the
   distance. Don't change the beat book to make it fit; tell Jeff.

## 4. The catalog

When you build or replace a component (a desk, a prop, a costume), find its `id` in
`catalog` and tell Jeff which actor or asset now represents it. Only edit `beatbook.json` if
Jeff asks you to, and then change only the fields he names (usually `status`).

## 4a. Character looks

The catalog's character and extra entries carry `look` (the spec) and `looks` (the chosen
images); wardrobe entries carry `look.wearer`, `look.costume` and `look.era`. The top-level
`looks` block lists the views. Chosen images are in `Previs/Looks/<id>/`. They are made with
`Tools/looks_console/` on the image machine; don't edit `look` or `looks` from Unreal.

## 5. How to work

- Read the level before changing it. Work in small batches and save after each one.
- After each batch, report what changed: actor labels, locations and rotations.
- **Don't pilot cameras** to take shots. Place cameras by setting their transforms.
- Save review screenshots to `Saved/Screenshots/Review/` with a version suffix (`_v6` and up).
- Ask Jeff first before you delete actors or assets, change project settings or plugins,
  rename or move existing assets, or start a long build.
- If an MCP call fails, report the error as it is and stop. Don't retry in a loop.
