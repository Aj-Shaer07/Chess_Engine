# Evergreen NNUE

NNUE v2 is the default website opponent. Rebuild the native extension after checking out this version. Only training needs PyTorch and NumPy.

## Selecting an opponent

Send `"bot": "nnue-v2"` or `"bot": "classical"` to `POST /api/engine-move`. The response identifies the selected bot. Omitting the field uses the default reported by `/health`. Each request selects its own evaluator. The Python fallback supports only Classical. Missing or corrupt v2 weights cause an explicit startup error in native mode.

The `EVERGREEN_NNUE` variable controls the standalone native adapter for experiments. It does not override named web opponents.

## Million-position model (v2)

The training source is the [Lichess CC0 evaluation database](https://database.lichess.org/#evals). The original run streamed the first 240 MiB of the Zstandard JSONL export. The database changes over time. The SHA-256 of the compressed prefix used here was 292819CF4B60C816447F5DFED15572333777FE209CFFFE4BDA289936A3192272.

Run from the repository root after installing the native extension and training dependencies. The commands below use Bash.

~~~bash
python -m pip install torch numpy zstandard
export EVERGREEN_NNUE=0 EVERGREEN_ONLINE_TABLEBASE=0
curl -fL --range 0-251658239 --max-filesize 251658240 https://database.lichess.org/lichess_db_eval.jsonl.zst -o eval-prefix.zst
python -m nnue.prepare_large eval-prefix.zst packed
python -m nnue.train_large packed candidate.nnue
python -m nnue.check_large packed candidate.nnue
python match_native.py --all-openings --nnue candidate.nnue --workers 8 --output match.pgn
python -m nnue.finish_match match.pgn complete.pgn candidate.nnue
~~~

Increase the download range and size limit together if a newer export has too few qualifying positions. Training records are 68 bytes each, with 32 padded side-relative feature indices, a Stockfish score and a classical baseline (little-endian 16-bit). The deepest evaluation with node count as tiebreaker supplies the first principal variation. Exclude checks, best captures and promotions, mates, depths below 12, positions with at most six pieces, and scores beyond 800 centipawns for either engine. The split is by distinct normalized inputs, not source game, since Lichess does not supply game identifiers. Positions from related lines may occur across the split.

The 18-epoch run used 1,000,000 training inputs and 32,000 disjoint validation inputs. Model selection minimizes the sum of average absolute error overall and on positions within 200 centipawns of equality. The final integer network reduced mean absolute error from 111.31 to 93.27 centipawns on validation and from 107.06 to 100.66 on 2,404 additional positions from a separate Evergreen match after excluding overlap. At depth 8, v2 scored 22 wins, 15 draws and 11 losses against Classical across 24 openings played with both colors (29.5/48).

## Design

The model has 768 piece, color and square features per perspective. Black's view flips ranks and exchanges friendly and enemy colors. Both perspectives share a 64-unit feature transformer. C++ computes both accumulators at the root and adds or removes only the changed features for descendants. Each search ply retains its parent's state for siblings. A null move swaps the ordering of the views without moving pieces.

The output layer reads the clipped activations for the mover and opponent. Its prediction in pawns becomes a White-relative correction capped at 120 centipawns. The correction fades with the halfmove clock and is disabled with six or fewer pieces. Book, search depth, mate and tablebase logic remain independent. The network cannot replace the classical evaluator on its own.

The 98,702-byte file contains the ASCII magic EGNNUE01, a little-endian CRC32 of the body, then signed little-endian 16-bit values scaled by 4096. Order is hidden bias, 768 input rows, two output rows, scalar bias. Test with python -m unittest test_nnue to check the integer implementation and compare incremental updates with fresh calculations.

## Reproduce v1 training

Run these commands from the repository root using Bash. Install the project first and provide a local Stockfish 16 executable. The original run used CPU PyTorch 2.9.1. Use a fresh output path to preserve the bundled model.

~~~bash
python -m pip install torch numpy
python nnue/positions.py *.pgn > positions.txt
python nnue/label.py /path/to/stockfish --workers 6 < positions.txt > labels.txt
python -m nnue.train labels.txt candidate.nnue
EVERGREEN_ONLINE_TABLEBASE=0 python match_native.py --nnue candidate.nnue --extra --workers 8 --output results.pgn
~~~

The original run used only the seven tracked PGNs at d94d53a. Game-level splitting precedes deduplication of normalized network inputs. Sampling adds up to three quiet continuations. The teacher searches 4,000 nodes per position on one thread per worker. Samples with a best capture or promotion, mate scores or large evaluations are excluded. Training favors positions near equality and selects the epoch with the lowest validation error within 200 centipawns of equality. Never select a checkpoint on the independent test set.

## Initial v1 measurements

The selected model used 16,362 training and 2,022 validation positions. The deployed integer evaluator reduced validation mean absolute error from 138.52 to 132.67 centipawns. On 2,408 separate positions from the subsequent 72-game bishop-ending match, error rose from 106.94 to 110.80. The difference suggests limited generalization. On the 12 extra opening pairs at depth 6, NNUE scored 7 wins, 7 draws and 10 losses. These tests provide no basis for a strength upgrade. The website uses v2. The v1 weights are retained for reproducibility.
