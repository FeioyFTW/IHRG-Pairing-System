# IHRG Swiss Manager

A web app for running the **preliminary (Swiss) rounds** of the NTU Inter-Hall Recreational Games
(IHRG). It pairs the halls round by round with the FIDE Dutch Swiss system, records each match
board by board, and ranks the halls with the tiebreaks each game's charter asks for.

The same app runs three ways:

| | For | Needs |
|---|---|---|
| [Docker](#quick-start-docker) | running it on a server or your own computer while developing | Docker |
| [Python](#running-without-docker) | development without Docker | Python 3.11 |
| [Desktop app](#desktop-app) | organisers: double-click and go | nothing (Windows `.exe` / macOS `.app`) |

---

## Contents

- [Features](#features)
- [Quick start (Docker)](#quick-start-docker)
- [Running without Docker](#running-without-docker)
- [Desktop app](#desktop-app)
- [Running a tournament](#running-a-tournament)
- [Setting up each IHRG game](#setting-up-each-ihrg-game)
- [Saving and resuming](#saving-and-resuming)
- [How pairing works](#how-pairing-works)
- [Tiebreaks](#tiebreaks)
- [API](#api)
- [Project structure](#project-structure)
- [Development notes](#development-notes)

---

## Features

- **Five pages:** Home, Tournament Setup, Pairing, Results, Standings.
- **Any game:** type the game name, then choose its tiebreaks and scoring. There are no built-in
  game presets; [`CHARTER_DEFAULTS.md`](CHARTER_DEFAULTS.md) lists the settings for each IHRG game.
- **FIDE Dutch pairing** of score brackets, with down-floaters, Hall A / Hall B balance, no
  rematches and a fair BYE.
- **Configurable tiebreaks:** board wins, set (leg) wins, raw or remaining score, Buchholz,
  Sonneborn-Berger, direct encounter and first board wins, each higher- or lower-is-better.
- **Board-by-board results:** each board's winner (or a draw), with legs won and raw score when the
  tiebreaks use them.
- **BYE allocation:** round points, board wins, set wins and raw score for a BYE, set per game
  (the raw score can also be entered on the Results page each round).
- **Withdrawn and disqualified halls:** keep their past results and are left out of later pairings.
- **Manual pairings:** set a round's pairings by hand instead of generating them, or edit the
  latest round's pairings with the pencil button (force any pair, swap sides, or re-pair with
  Swiss after editing the standings), with undo.
- **Manual standings edits:** the pencil button on Standings lets you type any hall's round
  points or tiebreak values. Edits are kept as corrections on top of the round results, and the
  pairing of later rounds uses them.
- **Rollback** to the end of the previous round, with undo.
- **Copy table as image** on the Pairing, Results and Standings pages, ready to paste into a chat.
- **Auto-save** at every step: browser storage, a server copy, and an optional `.json` save file
  the organiser chooses (Chrome and Edge).

---

## Quick start (Docker)

```sh
git clone https://github.com/FeioyFTW/IHRG-Pairing-System.git
cd IHRG-Pairing-System
docker compose up --build
```

Open <http://localhost:8000>. It goes to the Home page.

- The project folder is mounted into the container and uvicorn runs with `--reload`, so edits to
  the pages or the Python code take effect without a rebuild.
- The server copy of the tournament is saved as `app/saved_tournament.json` (ignored by git).
- To stop: `Ctrl+C`, or `docker compose down`.

---

## Running without Docker

Python 3.11 (the version the Docker image uses):

```sh
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Then open <http://localhost:8000>.

Saved data goes next to `app/main.py`, as in Docker. Set `IHRG_DATA_DIR` to save it somewhere else.

---

## Desktop app

The app can also be packed with PyInstaller into a program organisers double-click: no Docker,
no Python, no terminal. It runs the same server on `127.0.0.1` (port 8765, or the next free one)
and opens the pages in their own Edge or Chrome window. Closing the window stops the app.

Build it on the system you are building for:

```powershell
# Windows: builds desktop\dist\IHRG Swiss Manager.exe (one file, about 16 MB)
powershell -ExecutionPolicy Bypass -File desktop\build-windows.ps1
```

```sh
# macOS: builds desktop/dist/IHRG Swiss Manager.app
sh desktop/build-mac.sh
```

Both need Python 3.10 to 3.12. The build output (`desktop/build/`, `desktop/dist/`) is not
committed; to share a build, attach it to a GitHub Release.

The desktop app keeps its data in a per-user folder (`%APPDATA%\IHRG Swiss Manager` on Windows,
`~/Library/Application Support/IHRG Swiss Manager` on macOS) and cleans up after itself. See
[`desktop/README.md`](desktop/README.md) for building, handing the app to organisers (it isn't
code-signed), where files are kept, ports, and how it closes.

---

## Running a tournament

The pages follow the order of a tournament. The menu at the top links them all.

### 1. Home

- **Create new tournament** opens Tournament Setup. While a tournament is in progress, the button
  continues it instead.
- **Load previous tournament** opens a `.json` save file.
- **Resume it** reloads the last tournament saved on the server, for example in another browser.

### 2. Tournament Setup

| Part | What to fill in |
|---|---|
| Game name and tournament name | The game name is required. The tournament name defaults to "*game name* – *date*". |
| Step 1: Select Participating Halls | Tick the halls taking part (the 23 NTU halls are listed). |
| Step 2: Tiebreak Settings | Add tiebreak levels in order of precedence. Each has a label (any name), a tiebreak from the menu, and an order (higher or lower is better). Round points always come first. |
| Step 3: Round Win & BYE Allocation | Points per round win (default 1), boards per match (default 5), and what a BYE is worth: round points, plus board wins, set wins and raw score when those tiebreaks are used. |
| Save file (optional) | **Choose save file** picks a `.json` file that every save then updates (Chrome and Edge). |

**Start tournament** checks that everything is filled in. Once started, the halls, tiebreaks and
scoring are fixed. The BYE values can still be changed later on the Results page.

### 3. Pairing

- **Generate Round 1 Pairing** draws a random seed order for the halls, then pairs Round 1. The
  seed order is fixed from then on (**Seed order** shows it).
- Later rounds are paired from the standings once the previous round's results are committed.
- **Set pairings manually** (next to Generate) lets you choose the halls for each lane and the
  BYE yourself. **Start from the automatic pairing** fills in what Generate would give, so you
  only change what you need. Repeat matches are flagged and need ticking "Allow repeat matches".
- The **pencil** button next to the latest round's title turns its pairing table into menus.
  Pick a hall in any slot to force a pair: the hall it replaces moves to the picked hall's old
  slot, so every hall stays placed once. **⇄** swaps Hall A and Hall B in a lane. **Re-pair with
  Swiss** pairs the round again from the standings (including Standings edits) for you to review.
  **Save pairings** keeps the results already entered for lanes whose Hall A and Hall B don't
  change; a committed round is un-committed so its results can be checked and committed again.
  **Undo** brings the old pairings back. To redo an earlier round, roll back to it first.
- If the standings are edited after a round is paired, the Pairing page says so and suggests
  re-pairing that round.
- **Remove DQ/Withdrawn hall:** the hall's past results are kept, it is left out of future
  pairings and is shown as withdrawn or DQ in the standings. This can't be undone.
- **Roll back** returns the tournament to the end of the previous round. **Undo rollback** brings
  it back.

A field of *N* halls can play at most *N* − 1 rounds (even *N*) or *N* rounds (odd *N*) without
rematches. The app refuses to pair beyond that.

### 4. Results

Each match is a "lane". For each board, choose the winner (Hall A, Hall B or Draw) and, when the
tiebreaks use them, enter the legs won and raw score. A drawn match gives each hall half the win
points. **Commit results** saves the round and updates the standings; after that, the next round
can be paired.

The BYE hall gets the Step 3 BYE allocation automatically, and so does the winner of a lane whose
opponent withdrew or was disqualified. **Edit values** changes the allocation for this round only;
**Restore Step 3 values** puts the Step 3 values back.

### 5. Standings

Rank, round points and every tiebreak in Setup order, calculated by the server after each round.
Withdrawn and disqualified halls are marked.

The **pencil** button next to the title turns the table into boxes: type the round points or any
tiebreak value you want for a hall (for "First board wins", one number per board separated by
commas) and **Save changes**. Each edit is stored as a correction (the typed value minus the value
worked out from the results) in the tournament's `standingsAdjustments`, so:

- it still counts after later rounds are committed;
- the pairing engine uses it too, so the next round is paired from the edited standings;
- a change to round points also feeds other halls' Buchholz, Sonneborn-Berger and direct
  encounter, as a real result would. Values you type yourself always show exactly as typed.

Edited values are marked ✎. In edit mode, **Reset** next to a hall removes its corrections.

---

## Setting up each IHRG game

[`CHARTER_DEFAULTS.md`](CHARTER_DEFAULTS.md) is the guide for the 8 Swiss games (Boggle, Carrom,
Chinese chess, Darts, International chess, Othello, Scrabble, Weiqi). It gives, for each game:

- the tiebreaks to add in Step 2, in order, with their Order setting;
- the Step 3 values (points per win, boards per match, BYE allocation);
- the charter text each value comes from, and the assumptions made where a charter is unclear.

The values come from the AY26/27 charters. Check them against the current charter before each
season.

---

## Saving and resuming

The tournament is one object, kept in three places:

| Where | When it is saved | Used for |
|---|---|---|
| Browser storage (`localStorage`, key `ihrg-swiss-manager:tournament`) | every change | the tournament in progress in this browser |
| Server copy (`POST /state/tournament`, file `saved_tournament.json`) | when the tournament starts, a round is paired, results are committed, a hall is removed, or a round is rolled back | **Resume it** on Home, from any browser |
| Save file (`.json`, chosen in Setup) | at the same moments as the server copy | a copy the organiser keeps; **Load previous tournament** |

- **Save button** (Pairing, Results and Standings, also Ctrl+S / Cmd+S): saves the tournament as
  it is now to the save file, straight away. That includes results typed for lanes that aren't
  finished and a round that isn't committed yet, so nothing has to be committed first. Next to it,
  "Unsaved changes" means the file is behind what's on screen. With no save file chosen yet, the
  first press asks where to save (Chrome and Edge) and later presses update that same file; other
  browsers download a copy. Edits open with a pencil button are saved first. Loading the file
  (Home: Load previous tournament) brings everything back, part-entered results included.
- The save file uses the browser's File System Access API, which only Chrome and Edge have. In
  other browsers everything else works; the app shows once per tournament that no save file is
  chosen.
- The file format is `{"format": "ihrg-swiss-tournament", "formatVersion": 1, "savedAt": …,
  "tournament": {…}}`. The server refuses files in another format or from a newer version.
- Browser storage belongs to one address: `http://localhost:8000` and `http://127.0.0.1:8000`
  have separate tournaments.
- Copying tables as images needs `http://localhost` or HTTPS (a browser rule for the clipboard).

---

## How pairing works

The engine is in [`app/engine/dutch_swiss.py`](app/engine/dutch_swiss.py).

1. **Ranking.** Halls are ranked by round points, then by the tiebreaks in Setup order, then by
   seed number (lower first).
2. **BYE.** With an odd number of halls, the BYE goes to the lowest-ranked hall that hasn't had
   one yet, provided the others can still all be paired without rematches.
3. **Score brackets (FIDE Dutch, C.04.3).** Brackets are paired from the top down. In each
   bracket the top half plays the bottom half (1 v 5, 2 v 6, …), trying transpositions and then
   exchanges until a valid pairing is found. Halls that can't be paired in their own bracket
   float down and are paired first in the next one.
4. **Choosing between valid pairings**, in order: fewest down-floaters; float the lowest scores;
   Hall A / Hall B preferences; avoid floating the same hall the same way two rounds running.
5. **No rematches.** A pairing is only accepted if everyone below can still be paired with
   opponents they haven't met.
6. **Hall A / Hall B** are balanced like chess colours. Step 4 prefers pairings that respect each
   hall's side preference (FIDE colour rules); then, in each match, the hall that has been Hall A
   less often becomes Hall A, and on a tie the sides alternate from the last round.
7. **Fallback.** If the bracket search can't finish (for example, a nearly exhausted field), a
   global maximum-weight matching (NetworkX) pairs the round instead. It allows a rematch only
   when no other complete pairing exists.

Tables are numbered from the top score bracket down.

---

## Tiebreaks

The engine is in [`app/engine/tiebreaks.py`](app/engine/tiebreaks.py). Each tiebreak level is
`{"type": …, "order": "desc" | "asc"}` (`desc` = higher is better).

| Setup menu | `type` | Value |
|---|---|---|
| Board wins | `board_wins` | Boards won over all rounds (a drawn board counts 0.5) |
| Set (leg) wins | `set_wins` | Sets or legs won over all rounds |
| Raw Score / Remaining Score | `remaining_score` (also `total_score`) | Sum of the raw scores entered; use `asc` when lower is better (Darts remaining score) |
| Buchholz (opponents' round points) | `buchholz` | Sum of opponents' round points; a BYE adds 0. Optional `cut_lowest`, `cut_highest` |
| Buchholz (opponents' board wins) | `buchholz_boards` | Sum of opponents' board wins |
| Sonneborn-Berger | `sonneborn_berger` | Sum of (round points earned × opponent's round points) |
| Direct encounter | `direct_encounter` | Round points earned against halls on the same round points |
| First board wins (board 1, then 2, …) | `first_board_wins` | Board 1 wins, then board 2, and so on, compared one board at a time |
| (API only) | `custom_round_metric` | A value from each round's `custom_data`: `key`, and `mode` `sum`, `avg` or `opponent_sum` |

An unknown `type` counts as 0. Ties left after the last tiebreak are broken by seed number.

---

## API

FastAPI also serves interactive API docs at <http://localhost:8000/docs>.

### Pages and scripts

| Route | Serves |
|---|---|
| `GET /` | Redirects to `/home` |
| `GET /home`, `/setup`, `/pairing`, `/results`, `/standings` | The pages in `app/pages/` |
| `GET /tournament-file.js` | Shared save and load code for the pages |
| `GET /desktop.js` | Desktop-app check-in script (does nothing outside the desktop app) |

### Engine

**`POST /pair`** pairs the next round.

```json
{
  "players": [
    {
      "id": "hall-1", "name": "Hall 1", "tpn": 1,
      "history": [
        {
          "round_num": 1, "opponent_id": "hall-2", "outcome": "WIN",
          "score_earned": 1, "color": "W",
          "boards": [{ "board_num": 1, "legs_won": 2, "legs_lost": 0, "raw_score": 0 }],
          "custom_data": {}
        }
      ]
    }
  ],
  "tiebreak_configs": [{ "type": "board_wins", "order": "desc" }],
  "is_last_round": false
}
```

- `score_adjustment` and `tiebreak_adjustments` (optional, per player) are the manual corrections
  from the Standings page: a number added to the round points, and one entry per tiebreak level
  (a number, a list per board for `first_board_wins`, or `null`).
- `outcome`: `WIN`, `DRAW`, `LOSS` or `BYE`. `color`: `W` (Hall A), `B` (Hall B) or `BYE`.
- `opponent_id` is `null` for a BYE. `is_forfeit` (optional) marks a forfeit.
- `custom_data` can carry precomputed values (`board_wins`, `set_wins`, `total_score`,
  `board_points` for first board wins); when `boards` is given they are worked out from it.

Response:

```json
{
  "pairings": [
    { "board": 1,
      "white": { "id": "hall-1", "name": "Hall 1", "score": 1, "bw": 3 },
      "black": { "id": "hall-4", "name": "Hall 4", "score": 1, "bw": 3 } }
  ],
  "bye": { "id": "hall-7", "name": "Hall 7" }
}
```

`white` is Hall A and `black` is Hall B. `bye` is `null` with an even number of halls. Asking for
more rounds than the field allows returns 400.

**`POST /standings`** takes the same `players` and `tiebreak_configs` and returns the ranking:

```json
[{ "rank": 1, "id": "hall-1", "name": "Hall 1", "tpn": 1, "score": 3, "tiebreaks": [9, 4.5] }]
```

### Saved tournament

| Route | Does |
|---|---|
| `GET /state/tournament` | `{"has_state": true, "file": {…}}`, or `{"has_state": false}` |
| `POST /state/tournament` | Saves a tournament file (checked as described in [Saving and resuming](#saving-and-resuming)) |
| `DELETE /state/tournament` | Deletes the server copy |
| `GET` / `POST` / `DELETE /state` | A separate slot (`tournament_state.json`) used by the original single-page UI in `app/tests/index.html` |

### Desktop app only

`GET /desktop/info`, `POST /desktop/heartbeat` and `POST /desktop/closing` let the desktop app
stop when its last window closes. Outside the desktop app they answer `{"desktop": false}`.

---

## Project structure

```
IHRG-Pairing-System/
├── app/
│   ├── main.py               FastAPI app: pages, engine API, saved tournament, desktop mode
│   ├── engine/
│   │   ├── dutch_swiss.py    FIDE Dutch pairing engine
│   │   └── tiebreaks.py      Player and round data, tiebreak calculations
│   ├── pages/                The frontend (plain HTML, CSS and JavaScript, no build step)
│   │   ├── home.html, setup.html, pairing.html, results.html, standings.html
│   │   ├── tournament-file.js  Save file, server copy and loading
│   │   └── desktop.js          Desktop-app check-in
│   └── tests/
│       └── index.html        The original single-page UI (kept for reference, not served)
├── desktop/                  PyInstaller build of the desktop app (see desktop/README.md)
├── CHARTER_DEFAULTS.md       Settings for each IHRG game, from the charters
├── Dockerfile, docker-compose.yml
└── requirements.txt
```

---

## Development notes

- **Frontend:** each page is a single HTML file with its own CSS and JavaScript, and no
  framework or build step. The pages share state through browser storage and
  `tournament-file.js`, and call the engine through `/pair` and `/standings`.
- **Backend:** FastAPI with Pydantic models. The engine needs only NetworkX besides the standard
  library.
- **Tests:** there are no automated tests.
- **Data files** `app/saved_tournament.json` and `app/tournament_state.json` are ignored by git.
