# Evergreen Chess

Play Evergreen in your browser on the `lovable-webapp` branch.
Run from the repository root with Python 3.10 or newer. Linux and macOS need a C++17 compiler and Python development headers to build the pybind11 extension. Windows users can build the extension with the steps below before starting Uvicorn.

```sh
python -m pip install -r requirements.txt
python -m uvicorn api:app --host 127.0.0.1 --port 8127
```

Open [Evergreen Chess](http://127.0.0.1:8127/) and click or drag a piece. Use the **Depth** dropdown beside Evergreen to change the next search from 1 to 8 without resetting the board. Higher values take longer. Opening book and tablebase moves bypass search. Use **New game** to select your side and starting depth. Arrow keys step through moves. **Play** returns to the latest position. Games and preferences are stored in the current browser.

Evergreen automatically claims a draw when the same position occurs for the third time or when 50 moves by each side have passed without a pawn move or capture. The move completing the draw is played, the clock stops, and any queued premove is discarded.

Premoves are on by default in Play and Analysis. Click or drag during the engine's turn to queue one move. It plays only if legal after the engine replies. Press Escape, right-click the board, or click the queued move button to cancel. Disable premoves in board settings.

FastAPI serves the website from `web/` without a frontend build. The [API docs](http://127.0.0.1:8127/docs) describe the legal position and engine move endpoints. Run from the repository root so the engine can find the Syzygy files.

## Opponents

**NNUE v2** is the default web opponent. It adds a neural correction trained on one million positions to Evergreen's handcrafted evaluation. Choose **Classical** in **New game** for the original evaluation. Click the bot name beside the board to reopen the chooser. **Analysis** has its own opponent selector. Saved games remember their bot. Older games with moves and no opponent recorded resume as Classical.

Both opponents use the same C++ search. Without the extension, only the Python Classical fallback is available. The [NNUE guide](nnue/README.md) covers API selection, training, validation and match results.

## Bot vs bot

Select **Bot vs bot** beside **New game** to watch NNUE v2 play Classical. Choose White, then set each bot's depth (1 to 8) and time control independently. Custom clocks accept minutes, seconds and an increment in seconds per move. Either bot can play without a clock.

Keep the game tab open during the match. Each clock includes the round trip to the server. The brief display delay between moves counts against neither clock. **Pause** cancels the current search and freezes the clock. **Resume** starts that search again. **Rematch** swaps colors and keeps each bot's settings. Use **Games** to revisit previous matches.

## NNUE endgame search

The NNUE search uses mate-distance bounds in the main and tactical searches. With six or fewer pieces the neural correction is always zero, so a normal search skips accumulator updates. Local tablebase results can be reused within a search. Mate distances are calculated separately.

In positions with at most ten pieces and at least one rook or queen, the engine checks the cost of further bonus iterations after completing both the selected depth and at least depth 8. It skips further whole-tree bonuses for a tablebase-scale or mating score after 250,000 main nodes, or an advantage of at least 700 centipawns after a million main nodes. Both score thresholds apply to either color. Forcing lines can still extend beyond that depth. Close endings retain their bonus iterations. This is a search heuristic, so the chosen move and reported mate length can change.

## Endgame tables

Evergreen checks positions with up to six pieces including kings, provided castling rights are gone. Three- and four-piece Syzygy tables ship with the app. To use larger local tables, place WDL and DTZ files in `data/syzygy/5/` and `data/syzygy/6/` and restart. Only local tables are used inside the search.

For missing five- and six-piece positions the server sends the current FEN (without game history, with the move number normalized) to [Lichess](https://github.com/lichess-org/lila-tablebase) over HTTPS. Set `EVERGREEN_ONLINE_TABLEBASE=0` to disable this. The server caches successful responses and falls back to the selected depth on a timeout, missing data or service error. The `/health` endpoint reports the largest local material count and whether online lookup is enabled.

## C++ search

Play and Analysis use the same native engine. Python handles request validation, the opening book, Syzygy probes, game state and notation. C++ handles search, move generation, ordering, the transposition table and evaluation. It reads the base numeric tables from `algorithms/evaluation.py` at startup. Restart the server after changing the tables.

On Windows with 64-bit CPython, stop the local server before building. Use the same interpreter for the build and Uvicorn.

```powershell
python -m pip install pybind11==2.13.6 ziglang==0.13.0
python native/build_windows.py
python -m uvicorn api:app --host 127.0.0.1 --port 8127
```

Check [local health](http://127.0.0.1:8127/health) for `"engine": "cpp"`. If the extension is absent, the web server falls back to the original Python engine. Set `EVERGREEN_ENGINE=python` before startup to force that reference implementation. The standalone Python search and match scripts remain available.

Run `python -m unittest test_native` after building. Reference mode (`native.new_engine(reference=True)`) preserves the original C++ port for comparisons with Python. The tests compare move order, static evaluations, search decisions, node counts, cache hits and cutoffs. They include castling, en passant, promotions, repetition, tablebase transitions and cancellation. Run `python -m unittest` for the complete Python suite.

For a longer comparison of the original port with Python, run `python benchmark_native.py --samples 1000`. It replays the game ending at 30.Kf5, clears both caches for each depth from 4 to 6, compares search statistics, plays the position with colors swapped at depth 3, and runs additional deterministic shallow searches. Timings are local to the machine running the test.

## Trading into bishop endings

With one bishop per side on opposite colors and no knights, Evergreen rewards bishop pressure near the enemy king while a friendly rook or queen can help. Once the heavy pieces leave, it discounts a material advantage when there is no safe pawn advance. Extra pawns, multiple free passers and imminent promotion reduce that discount. This heuristic changes move selection without declaring a draw or overriding a tablebase result.

In pure rook endings, Evergreen also rewards attacks on pawns that lack pawn protection and seventh-rank activity against pawns or a king on the back rank. The search depth and tablebase limits are unchanged.

## Connected passed pawns

The native and Python evaluations give a larger bonus to advanced passed pawns that are level or one rank apart on adjacent files. A blocked route or nearby defending king reduces the bonus. A rook with a clear line behind an advanced passer earns extra credit.

The default C++ engine also searches two extra plies within its existing extension budget when the last queen is captured and a connected passed pawn has reached the fifth rank or beyond. This can cost extra search time. The depth-8 regression in `test_native.py` checks the rook defense after 35.Qe3 and its color reversal.

## Earlier depth 6 strength comparison

The default C++ engine keeps transposition entries within one root search, gives forcing pawn attacks priority and reduces their search less. It also scores loose pieces, favorable attacks and exposed king files. The Python fallback and native reference mode omit those search and threat changes. Rebuild the extension after updating the source.

The opponent was the saved C++ binary from `3b28359`. Each opening was played twice with colors reversed, depth 6 for both sides, no random book and no clock. Both used the same endgame extensions, Syzygy tables and claimable draws. Games still running after 240 additional plies are listed separately.

| Games | Wins | Draws | Losses | Unfinished | Mean search ms, new / old |
|---|---:|---:|---:|---:|---:|
| [12 original openings](depth6-main.pgn) | 13 | 5 | 5 | 1 | 360 / 268 |
| [12 additional openings](depth6-extra.pgn) | 10 | 7 | 6 | 1 | 293 / 181 |

The results favor the new engine in these positions. The timings were measured with concurrent games on one computer. Timed play and performance on Render can differ. To repeat, save the old `_evergreen` extension outside the project before rebuilding, then run `python match_native.py --baseline PATH_TO_OLD_EXTENSION --workers 10 --output main.pgn`. Repeat with `--extra --output extra.pgn` instead of `--output main.pgn`.

## Time controls

Choose **New game** and select 10 min, 5 min, 3+2, 3 min, 1 min, 1+1, Unlimited or Custom. For example, 3+2 starts each player with three minutes and adds two seconds after every legal move. Custom accepts minutes, seconds and an increment in seconds.

White's clock starts when the game begins. Engine time includes network delays and the engine still searches at the selected depth. Undo restores both clocks. Switching to Analysis or another saved game pauses the current game. Refreshing the page keeps the running clock. Run `node --test test_clock.js` to check the clock logic.

## Analysis

Open [Analysis](http://127.0.0.1:8127/#analysis) to experiment without changing the saved game. Select a piece above or below the board and click a square. Drag existing pieces to move them, or right-click to erase. Use **Clear** for an empty board, **From Play** for the position you were viewing, or paste a FEN and choose **Load FEN**.

Set **To move**, **Play as**, depth and castling rights. Choose opposite colors for the first two settings to have Evergreen move first. Click **Play position**. Use **Edit position** to branch from a reviewed move, or **Restart** to replay the setup. The analysis session stays in memory until the page reloads.

## Deploy on Render

1. In the [Render dashboard](https://dashboard.render.com/), choose **New → Web Service** and connect the GitHub repository `Aj-Shaer07/Chess_Engine`.
2. Select branch `lovable-webapp` and runtime **Python 3**. Leave **Root Directory** empty.
3. Set **Build Command** to `pip install -r requirements.txt` and **Start Command** to `uvicorn api:app --host 0.0.0.0 --port $PORT`.
4. Set **Health Check Path** to `/health`, select an instance and deploy. Open the service URL and check that `/health` reports `"engine": "cpp"` with both `tablebase_loaded` and `opening_book_loaded` true.

One web service hosts the board and engine. Depth 8 can be slow on shared CPUs and engine searches run one at a time per process. See [Render's FastAPI guide](https://render.com/docs/deploy-fastapi).

## Defensive endgames

Select **Bishop defense** in Analysis for Black after 23.b4. Regression tests also cover the recapture on move 19, the pawn exchange on move 24 and the intermediate check that follows. Run `python -m unittest` to check both this game and the earlier pawn breakthrough.

Each comparison used the same 16 positions, both colors, 350 ms per searched move, ten workers and identical four-piece tables.

| Opponent | Wins | Draws | Losses | Mean depth, new / opponent | Match option |
| --- | ---: | ---: | ---: | ---: | --- |
| [aaf98bd](defense-350.pgn) | 15 | 8 | 9 | 4.96 / 5.20 | `--defense` |
| [b32fc16](defense-vs-older.pgn) | 14 | 8 | 10 | 5.11 / 5.83 | `--endgames` |

Repeat the first comparison with `python match.py --defense --ms 350 --workers 10 --output defense-rematch.pgn`. These are small, targeted tests. Timing depends on machine load and the updated search can take longer at fixed depth.

## Endgame benchmark

Select **Pawn breakthrough** in Analysis to test Black after 46.Kd4. With depth 4, the engine found 46...b5 and played 47...b4 against 47.Ba5 in a replay with the preceding moves.

Run `python match.py --endgames --ms 300 --workers 10 --output rematch-endgames.pgn` to compare against revision `b32fc16`. Both engines play both colors in 16 positions and use the same four-piece root tables. Search time is limited per move. In the [recorded games](endgames-300.pgn) the new engine scored 14 wins, 8 draws and 10 losses. One draw reached the 200-ply limit. Mean completed search depth excluding table moves was 4.63 for the new version and 5.18 for the previous version. Neither needed fallback moves.

These positions include development examples. The results describe this endgame suite and do not estimate overall Elo.

## Engine comparison

Run the tests and a fresh match from the repository root with Python, python-chess and Git installed.

```bash
python -m unittest
python match.py --ms 500 --workers 4 --output rematch.pgn
```

The output filename must be unused. The runner loads the original engine from Git commit `f44ab09115b9ee00f5ab7b9a2d1f6f8fc3f6247e` into a temporary package. Both engines use iterative deepening directly, bypassing the opening book and root tablebase. Each plays both colors from 12 fixed openings. The transposition tables are cleared between games.

The runner checks wall time at search nodes and uses the last completed iteration. If none yields a move, it uses a legal cached move or the first legal move. Games are drawn on threefold repetition, 100 reversible half-moves or 200 plies after the opening. Timing and machine load can change results.

| Budget per move | New wins | Draws | Original wins | Mean completed depth, new / original | Fallbacks, new / original |
| --- | ---: | ---: | ---: | ---: | ---: |
| [150 ms](match-150.pgn), 10 workers | 24 | 0 | 0 | 2.46 / 1.73 | 2 / 59 |
| [500 ms](match-500.pgn), 12 workers | 23 | 1 | 0 | 3.85 / 3.10 | 0 / 6 |

All wins ended in checkmate. The draw was by repetition. These games measure the combined search and evaluation changes at short time controls. They do not establish an Elo rating or isolate the effect of evaluation alone.

## Other branches and clients

The following project notes cover the earlier web and Flutter branches. For `lovable-webapp`, use the instructions above.

## Branches

- `webapp` - Web application branch
- `Flutter-apk` - Flutter mobile/app build branch

## Project Overview

This repository contains a chess AI project with two main delivery paths:

- A web application branch for browser-based play and analysis
- A Flutter branch for mobile and APK builds

## Git Workflow

### Clone the repository

```bash
git clone https://github.com/Aj-Shaer07/Chess_Engine.git
cd Chess_Engine
```

### Check available branches

```bash
git branch -a
```

### Update your local copy

```bash
git pull origin webapp
git pull origin Flutter-apk
```

### Useful Git commands

```bash
git status
git branch
```

Use the Git commands above before following the WebApp or Flutter run instructions.

## File Structure

```text
AI_MINIPROJ/
|-- README.md
|-- algorithms/
|   |-- __init__.py
|   |-- evaluation.py
|   |-- main.py
|   |-- move_generation.py
|   |-- move_ordering.py
|   |-- search.py
|   |-- tablebase.py
|   `-- transposition.py
|-- data/
|   `-- syzygy/
|       `-- 3-4-5/
|           |-- checksum.md5
|           |-- KBNvK.rtbw
|           |-- KBNvK.rtbz
|           `-- ...
|-- UI/
|   |-- chessboard.py
|   |-- evaluation_values.py
|   |-- game_controller.py
|   |-- landing.py
|   |-- main.py
|   |-- pieces.py
|   `-- values.py
`-- mindgambit/
    |-- android/
    |-- build/
    |-- ios/
    |-- linux/
    |-- macos/
    `-- windows/
```

## How To Run

### WebApp Branch

Use the `webapp` branch for the browser-based project.

#### Switch to the webapp branch

```bash
git checkout webapp
```

If the branch is only on the remote:

```bash
git fetch origin
git checkout -b webapp origin/webapp
```

#### Prerequisites

- Python 3.10+
- Node.js 18+
- npm

#### Create a virtual environment

Windows (PowerShell):

```bash
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
```

macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
```

#### Run the backend

```bash
cd backend
python -m pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

Backend URL:

- http://127.0.0.1:8000

Quick check:

- Open http://127.0.0.1:8000/health

#### Run the frontend

Open a second terminal from the project root:

```bash
cd frontend
npm install
npm run dev
```

Frontend URL:

- http://localhost:5173

#### Useful WebApp commands

Run the terminal engine game:

```bash
python algorithms/main.py
```

Run the backend health script:

```bash
python backend/scripts/health_check.py
```

Run the frontend build:

```bash
cd frontend
npm run build
```

### Flutter-apk Branch

Use the `Flutter-apk` branch for the Flutter app and APK build.

#### Switch to the Flutter-apk branch

```bash
git checkout Flutter-apk
```

If the branch is only on the remote:

```bash
git fetch origin
git checkout -b Flutter-apk origin/Flutter-apk
```

#### Prerequisites

- Flutter SDK
- Dart SDK
- Android Studio
- Android SDK and platform tools
- VS Code
- Git

#### Open the app folder

```bash
cd mindgambit
```

#### Get dependencies

```bash
flutter pub get
```

#### Run the app

```bash
flutter run
```

#### Run on a specific device

```bash
flutter run -d android
flutter run -d chrome
flutter run -d windows
```

#### Build the APK

```bash
cd mindgambit
flutter build apk --release
```

APK output:

```text
mindgambit/build/app/outputs/flutter-apk/app-release.apk
```

#### Build other targets

```bash
cd mindgambit
flutter build web
flutter build windows
```

## Notes

- If Flutter reports missing Android licenses, run `flutter doctor --android-licenses`.
- If the web branch uses a backend and frontend split, start both services before opening the app.
