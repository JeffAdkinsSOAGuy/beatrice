# Handoff log: beat book <-> Unreal

Both sides add an entry here instead of relying on pasted messages. Newest at the bottom.
Agreement: the Unreal side never edits `beatbook.json`; the beat book side names the scene,
beats and characters that changed, so only those are re-keyed.

## 25 Nov - Unreal side (fenwick_a)

- `LS_FenwickOffice_A` keyed from the current beat book, including the beats 3-9 pursuit and
  the revised ghost moves in beats 1, 2 and 6. Old sequences deleted. No cameras. 24 fps.
  Ends on Felicity's mirror exit (frame 5863, 4:04.3); playback end 5864.
- Action lines are lettered markers (labels can't be set); see `Markers_FenwickOffice_A.md`.
- Building the ghost-entry "unzip": SM_Panel_GHOST_ENTRY unzips onto a painted 1840s winter
  street, snow and cold light come through, the ghosts walk in, it re-zips. Timing hangs off
  the ghosts' entry keys (about 0:02).
- Reported collisions and the interpretations it made where the beat book was silent.

## 25 Nov - beat book side (reply)

Written into `beatbook.json`.

**Interpretations confirmed** (now in `conventions`): gives ground = backing away facing the
pursuer, 0.5 m/s, at most about 1 m (longer retreats back off, turn and walk); TURN then CROSS
on one line, mid-walk LOOK/TURN keyed after arrival; LOOK after STOP overrides facing; default
pace measured 1.1 m/s; start facings in each scene's `start_facing` (Durand and the manager face
each other). LOOK targets now resolve to marks: `drawer`, `candle`, `portrait`, `desk` were added
to the set; ledger = the manager; pocket and note = Beatrice. Doors open inward on every ENTER
and EXIT. Seated marks hold a standing pose until there is a seated one.

**Unzip:** FX lines added to beat 1 (UNZIP at 0:00, REZIP at 0:03, both marked as following the
ghosts' entry keys, so the Unreal timing wins). Catalog: `fx.panel_unzip` (replaces the old
ripple), `piece.backdrop_1843`, `fx.snow_through_panel`, `light.panel_cold`. No ghost keys changed.

**Collisions fixed - re-key only these (fenwick_a):**
- Beat 1, PER: RS1 > W12 > RS2 at 0:07 (new waypoint W12, clears the desk corner). Entry keys untouched.
- Beat 2, ART: enters at 0:13 and crosses at 0:15, a second behind Beatrice.
- Beats 3-4, DUR: D2a moved to (20, 275); the manager's exit now passes 55 cm behind him.
- Beat 5, DUR: 0:57 line no longer gives a facing; LOOK BEA decides.
- Beat 7, BEA: backing pace 0.5 m/s (same marks).
- Beat 9, DUR: backs one step D7 > W6b at 1:47, then at 1:49 turns and walks W6b > W6 > W9 > D4
  (brisk), turns to Beatrice at 1:53.
- Beats 9-11, DUR: D4 moved to (-270, -160), clear of the chair.
- Beat 11, PER: R2 > W11 > R4 (new waypoint W11, passes east of Patsy at P4).
- Beats 11-13, FEL: F3 moved to (-205, 40), clear of the desk.
- fenwick_b (not keyed yet): DB0 moved to (-270, -160).

**Deferred until the unzip is finished:** Percella and Felicity 30 cm apart through the panel at
0:02.5. The fix (staggered entries) re-times the unzip.

**Catalog additions for the builders:** `anim.seated` (seated poses), `anim.walk_back` (walks,
turns, backing away); `piece.door` must open on a hinge.

**Coverage:** a camera plan for fenwick_a is now in the scene's `coverage` block and in step 6 of
`START_HERE.md`. Don't build cameras until Jeff asks.

## 25 Nov - beat book side

Beat 8 (fenwick_a): the hidden pocket is now a costume detail in its own right
(`ward.beatrice_pocket`), and beat 8's coverage has two inserts: A090 (the pocket, the envelope's
corner showing) and new A095 (Durand's view of it). Catalog and coverage only: nothing to re-key.
