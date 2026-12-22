# Design notes

Working notes on what the program does and why. Source for the later full documentation and README.
Status: December 2026, branch `1-alternative-graph-logic`.

## Purpose

A desktop app that creates seating plans. The user gives a list of names, describes wishes in free
text ("Anna wants to sit next to Max"), and arranges tables in a 2D room. The program extracts rules
from the text and searches for a seating that satisfies as many wishes as possible. Target users are
non-technical (teachers, wedding planners), so installation must be simple and everything runs locally.

## Pipeline

```
names (CSV) ─┐
free text ───┴─> NLP layer (extraction.py) ─> rules ─> relation matrix (relations.py) ─┐
room / tables (room.py) ─> seat coordinates, distances ────────────────────────────────┴─> search (seating.py) ─> seating
```

## Rules

A rule is `(A, relation, B, strength)`: person A's wish about person B.

| Relation | Meaning |
|---|---|
| `next_to` | A wants to sit directly next to B |
| `not_next_to` | A does not want to sit next to B |
| `same_table` | A wants to be at B's table |
| `different_table` | A wants to be at a different table than B |
| `sit_alone` | A wants few people around (B = None) |

- Strength 0–5; the relation gives the sign. 0 = no effect.
- Rules are directed: A's wish about B and B's wish about A are separate and both count.
- Wishes are always soft; nothing is a hard constraint.
- A compound wish ("same table, but not next to") is written as several rules.
- Contradicting rules of one person about the same partner both count and are reported.
- Hand-written rules can be loaded from a CSV (`A,relation,B,strength`), e.g. `rules.csv`.

## Relation matrix

`M[a, b, r]` = strength of A's wish of type r about B (shape N × N × 5). `sit_alone` is stored on the
diagonal `M[a, a]`. Dense NumPy array: 500 people ≈ 1.25 M values, fine.

## Scoring

Distance `d` is counted in **seat steps** (neighbour = 1), not metres. Reason: a neighbour stays a
neighbour whether chairs are 0.5 m or 1.0 m apart; metres would make spacious tables score worse.

- `next_to`: s · g(d); g(1) = 1, falls exponentially, 0 at d0 = √d_max, floor −k.
- `not_next_to`: s · h(d); h(d) = 1 − (1+k)·e^(−(d−1)/τ) (−k when adjacent, towards 1 far away).
- `same_table` / `different_table`: +s if satisfied, −k·s otherwise.
- `sit_alone`: s · (1 − crowding), crowding = Σ over other people of e^(−(d−1)/τ).
- k = 0.5. Relation weights: next_to 1.0, not_next_to 1.1, same_table 1.0, different_table 1.1,
  sit_alone 1.0 (negative wishes weigh a little more).
- Total = sum of all wish scores. Mutual wishes therefore count twice.

## Room geometry

- Coordinates in metres, origin bottom left.
- A table has a centre (its position), a shape, a rotation in whole degrees around the centre, and a seat count.
  - Polygon: corner points relative to the centre (rectangle, triangle, any custom shape).
  - Oval: two radii; a round table is an oval with equal radii.
- Chairs: their centre lies on the table edge.
  - Polygon: each next chair goes to the side with the most free space left (0.6 m per chair);
    ties go to the longer side. Chairs on a side are evenly spaced and centred.
    Option "long sides only".
  - Oval: chairs equally spaced along the edge.
- Seats are numbered clockwise; seat 0 is the seat closest to the origin when the table is created.
  Rotating a table turns its seats with it (numbering stays).
- Distance between two seats:
  - same table: steps around the table (the ring closes);
  - different tables: steps to the table's closest seat + straight-line metres between the two
    closest seats ÷ 0.6 + steps from there to the target seat.
- Overlap marks: a chair closer than 0.6 m to another chair or another table is marked, but allowed
  (users may have smaller chairs). All pairs are checked; ~10 ms for 500 chairs, recomputed only
  when the layout changes.

## Search

1. Greedy start: people are placed one by one (strongest connections to already placed people first),
   each at the free seat that scores best so far.
2. Improvement: each person is moved to their best seat (swapping with whoever sits there) while the
   total strictly improves.
3. Best of 3 runs with different random tie-breaks.

Speed: the score is a sum over pairs of people, so a move only rescores the pairs of the people who
move (delta scoring, exact). One run: 100 people 0.2 s, 300 people 4.5 s, 500 people 24 s.
The search reports progress (0–1) and can be cancelled (`find_seating(..., cancel=, progress=)`).

## NLP layer (in progress)

Chosen approach: small local LLM + checks in code (no internet, names stay on the computer).

1. The text is split into numbered sentences.
2. One LLM call for the whole text. The answer format is forced by a JSON grammar: a list of rules
   (person, relation, partner, strength level, sentence numbers) and a status per sentence
   (`wish` / `unclear` / `no_wish`). Array sizes are bounded so a looping model can't run away.
3. Strength levels map to numbers: weak 2, normal 3, strong 5.
4. Checks in code: names are matched against the name list — exact, else the most similar name
   (rapidfuzz, ≥ 70/100) as a probable misspelling (shown as a note), else the rule is rejected.
   Invalid partner combinations are rejected; duplicate rules are merged (stronger strength kept).
5. Sentences marked as "not understood": status `unclear`; status `wish` without a valid rule;
   a rule from it failed a check; or it names a known person, produced no rule and is not `no_wish`.
   If the model's answer is broken, all sentences are marked.

GUI plan: "Text Input" tab; on submit, a loading bar while extraction and search run (cancellable);
an "Extracted rules" tab appears (optional to read, no confirmation needed); not-understood sentences
are coloured magenta/purple (depending on background lightness) with the hint
"Colored text parts not understood - please rephrase".

Model choice: benchmark of Qwen3-4B-Instruct-2507, Qwen3-1.7B, Gemma 3 4B, Llama 3.2 3B
(Q4_K_M GGUF, CPU) in en/de/fr/es/pt/zh — see `bench/README.md`. Result pending.

## Not built yet

- GUI (PySide6), packaging for non-technical users.
- Tags per person and focus points; tags will be referenced in text later and must be matched like names.
- Pre-seated people (the search doesn't move them).
- More people than seats (add a chair or deactivate guests in the GUI).
- Walls/windows, seats across a table, "sit at a specific place", full search (skip/revisit).

## Running

- Environment: micromamba env `seating_order` (Python 3.12 + uv); `uv sync` creates `.venv`.
- Console run: `.venv/bin/python run_slice.py [names.csv] [rules.csv]`
- Tests: `.venv/bin/python -m pytest test_slice.py`
- Benchmark: see `bench/README.md`

## Tags and focus points (2026-12-19)
- **Person** has a name and a list of tags (names CSV: optional `Tags` column, tags separated by `;`).
- A rule side can be a person, a tag (`tag:student`), `everyone`, or, for `close_to` / `far_from`, a focus point (`focus:stage`). Tag rules are expanded into one rule per person (pair); a person in both groups gets no rule about themselves; rules from several tags add up (both count).
- **alternating** (tags only): +s whenever a member of one tag sits directly next to a member of the other; each person gains most with the other group on both sides.
- **Focus point**: name, position (metres), and per selector (a tag, `everyone`, or `all tags` minus excluded tags) a mode (`close_to` / `far_from`) and a strength. A point without selectors affects nobody. Distance = metres / 0.6; close = s · e^(−d/τ), far = s · (1 − e^(−d/τ)): never negative, flattening out. Focus scores form a people × seats table U, recomputed on "Apply".
- **Text**: the model also gets the tag list and focus point names. Names win over tags (a hint is shown when a tag is spelled like a name). "Left", "front" etc. only work as named focus points; otherwise the sentence is marked.
- Model choice: Qwen3.5-4B (benchmark, prompt v2).

## GUI (PySide6, part 1)

Run: `.venv/bin/python gui.py [session.json]`. Example: `examples/demo.json`, names in `examples/names.txt`.

- **Files:** `project.py` holds the data model and save/load (no Qt in it). `room_view.py` draws the room, `people_panel.py` is the people list, `dialogs.py` has the table editor and the person picker, and `gui.py` is the main window and the background worker.
- **Project** (`project.py`) is the single source of truth. It holds the people (name, tags, lock), the tables (`TableSpec`: id, number, name, shape, position, size, seats, rotation, anchor), the text, the last extraction, and the seats as `seat_of = {name: (table id, chair)}`. When a table gets fewer chairs, the people on the removed chairs become unseated.
- **Session file:** indented JSON, one line per person, table, seat and rule (`pretty_json`). Save is at the top left. Autosave runs every 5 minutes, but only after the first manual save.
- **Workflow:** "Submit Text" runs the rule extraction (first half of the bar), then the search (second half). It runs in a `QThread`, so the window stays responsive. The red stop button cancels either phase. The extraction streams tokens, which is what makes cancelling and progress possible.
  - If the text, the names and the tags haven't changed since the last extraction (a hash of all three), the button reads "Recompute Seating" and only the search runs.
- **Excluded people** (right click in the list): unseated, greyed out, left out of the search together with the wishes by or about them. Seating them by hand includes them again.
- **Locks:** locked people keep their seat. `find_seating(..., fixed={person: seat})` puts them first and never moves or swaps them. Unlocked pre-seated people are moved freely. A lock only appears on seated people's name blocks.
- **Name blocks:** drawn on the seat, always horizontal and above every table. They show the seat number, then first name with middle initials above the last name, then the lock: "3. Richard P. / Feynman". Colour comes from the tags, with several tags shown as vertical stripes.
- **Seat 0 stays stable when moving:** `Table(anchor=...)` remembers where the origin lay when the table was created, so moving a table doesn't renumber its seats.

## Settings, languages, installation

- **Settings** (`settings.py`, `settings_dialog.py`, ⚙ top right):
  - interface language
  - a custom model path; if that file is missing, there is a warning at startup and the default model is used
  - links to the docs and the repo
  - "Uninstall everything", which starts the Inno Setup uninstaller and quits
  - The settings are saved as JSON in the user's config folder (`%APPDATA%\OpenSeating`, `~/.config/openseating`).
- **Translation** (`i18n.py`): `tr("English text", **values)`. The English text is the key, and `DE` holds the German texts. A missing translation shows the English text. The language applies after a restart.
- **Installation (decided):**
  - per-user installer (Inno Setup) into `%LOCALAPPDATA%\Programs\OpenSeating`, no admin rights
  - The model is split into parts (each under GitHub's 2 GB limit for release files) and attached to the release. The installer downloads the parts, joins them and checks the SHA-256.
  - Updates keep an intact model. If the settings name an existing custom model, the default model isn't downloaded.
  - The uninstaller removes the program folder, the model and the settings folder. Saved seating plans and custom model files are kept.
  - Builds run on GitHub Actions. Building by hand on a dual-boot laptop is described in `docs/build-laptop.md`.

### Second pass for skipped sentences

Small models sometimes label a sentence as a "wish" but write no rule for it. With the rules array before the statuses, the model tends to forget sentences while writing rules. If that happens, the same prompt is sent again with the note "your first answer had no rules for sentence(s) X, Y; answer only for these". The first answer and the second pass's rules for exactly those sentences are merged. The second pass only runs when a sentence was skipped, so most texts don't pay for it. A sentence still without a rule after that stays coloured.

## Tag colours
A tag keeps its colour: the project stores {tag: palette index} ("colors" in the session file). A new tag takes the lowest free index; a tag nobody has any more frees its index. Before, colours were assigned by alphabetical position, so a new tag shifted all later ones.

## not_alone
"X should not sit alone" / "Nobody should sit alone" (everyone). Score s * min(crowding, 1): the first neighbour counts fully, more add nothing, so a lonely person gains more from one neighbour than anyone from a second. (First built as the linear opposite of sit_alone; then a person could stay alone while others got second neighbours.) Not a sum over pairs, so improve() adds its change separately (seating.needs_delta, checked by brute force in the tests). A swap leaves everyone else's crowding unchanged; only moves to empty seats touch the neighbours.

## Installer (Windows)
PyInstaller folder build (`packaging/openseating.spec`) + Inno Setup (`packaging/openseating.iss`), built by GitHub Actions on a `v*` tag (`.github/workflows/release.yml`). The model lives on its own release `model-qwen3.5-4b` in two parts (uploaded once by `model.yml`), so app releases stay ~100 MB and never re-upload 2.7 GB. llama.cpp is compiled with GGML_NATIVE=OFF so it runs on any AVX2 CPU, not only on the build machine's. Uninstall removes program, model and settings; user-chosen files (plans, custom model) stay. Tested under Wine with Inno Setup 7.1.1: fresh install with download + join + checksum, update without download, custom model skip, missing release aborts cleanly, uninstall cleanup. See docs/releasing.md.

## Placeholder guests
"+1"s whose name is not known yet. `Person.placeholder` (shown italic/dashed, cleared on rename) and `Person.guest_of` (host; kept after rename). The search adds a normal-strength same_table wish guest→host. Placeholders take the host's tags and are not passed to the language model, so adding or removing one does not force a new extraction. Default name "{host}'s Guest {n}" (DE "Gast {n} von {host}"); the export will offer printing them as empty blocks.
