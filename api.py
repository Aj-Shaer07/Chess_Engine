import asyncio
import threading
from functools import partial
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

import chess
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

import algorithms.native as native
import algorithms.openingbook as openingbook
import algorithms.search as engine_search
import algorithms.tablebase as tablebase

app = FastAPI(title="Chess Engine API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# algorithms.transposition uses a global _table dict, so serialize searches
_search_lock = threading.Lock()

Bot = Literal["nnue-v2", "nnue-v3", "classical"]
# The CLI's evaluator override must never change a named web opponent.
_bots = {"classical": native.new_engine() if native.nnue_enabled else native.engine}
if native.engine:
    _bots["nnue-v2"] = native.new_engine(network=native.MODELS["2"])
    if hasattr(native._evergreen, "context_batch"):
        _bots["nnue-v3"] = native.new_engine(network=native.MODEL_DIR / "evergreen-v3d.nnue")
DEFAULT_BOT: Bot = "nnue-v2" if "nnue-v2" in _bots else "classical"


class EngineMoveRequest(BaseModel):
    fen: Optional[str] = None
    moves: List[str] = Field(default_factory=list)
    bot: Bot = DEFAULT_BOT
    depth: int = Field(default=4, ge=1, le=8)


class EngineStats(BaseModel):
    eval_cp: int
    depth: int
    time_ms: int
    nodes: int
    qnodes: int
    cutoffs: int
    tt_hits: int
    tt_probes: int
    max_ply: int
    max_qply: int


class EngineMoveResponse(BaseModel):
    bot: Bot
    uci: Optional[str]
    san: Optional[str]
    fen: str
    turn: str
    is_check: bool
    is_game_over: bool
    result: str
    info: Optional[EngineStats] = None
    legal: List[str] = Field(default_factory=list)
    reason: str = ""
    draw_on_timeout: bool = False


def _run_search(board: chess.Board, depth: int, cancelled=None, bot: Bot = DEFAULT_BOT) -> Dict[str, Any]:
    """Run engine search safely under lock and return JSON-serializable response."""
    engine_is_black = board.turn == chess.BLACK
    with _search_lock:
        if cancelled and cancelled():
            raise HTTPException(status_code=499, detail="Client disconnected")
        move, info = engine_search.search_with_info(
            board, depth, engine_is_black=engine_is_black,
            cancelled=cancelled,
            backend=partial(native.run, instance=_bots[bot]) if _bots[bot] else None,
        )

    if move is None:
        raise RuntimeError("Engine returned no move in an ongoing game")

    san = board.san(move)
    uci = move.uci()
    board.push(move)
    outcome = engine_search.game_outcome(board)

    return {
        "uci": uci,
        "san": san,
        "fen": board.fen(),
        "turn": "white" if board.turn == chess.WHITE else "black",
        "is_check": board.is_check(),
        "is_game_over": outcome is not None,
        "result": outcome.result() if outcome else "*",
        "legal": [] if outcome else [reply.uci() for reply in board.legal_moves],
        "reason": outcome.termination.name.lower().replace("_", " ") if outcome else "",
        "draw_on_timeout": board.has_insufficient_material(not board.turn),
        "info": {
            "eval_cp": int(info["eval_cp"]),
            "depth": int(info["depth"]),
            "time_ms": int(info["time_ms"]),
            "nodes": int(info["nodes"]),
            "qnodes": int(info["qnodes"]),
            "cutoffs": int(info["cutoffs"]),
            "tt_hits": int(info["tt_hits"]),
            "tt_probes": int(info["tt_probes"]),
            "max_ply": int(info["max_ply"]),
            "max_qply": int(info["max_qply"]),
        },
    }


@app.get("/health")
def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "engine": "cpp" if native.engine else "python",
        "default_bot": DEFAULT_BOT,
        "bots": list(_bots),
        "nnue_enabled": "nnue-v2" in _bots,
        "nnue_model": native.MODELS["2"].name if "nnue-v2" in _bots else None,
        "tablebase_loaded": tablebase.is_tablebase_loaded(),
        "tablebase_local_max": tablebase.LOCAL_PIECES,
        "tablebase_online_enabled": tablebase.ONLINE,
        "opening_book_loaded": openingbook.is_book_loaded(),
    }


def replay(req: EngineMoveRequest) -> chess.Board:
    try:
        board = chess.Board(req.fen) if req.fen else chess.Board()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid FEN: {exc}")

    if not board.is_valid():
        raise HTTPException(status_code=400, detail="Invalid chess position")

    for uci_str in req.moves:
        try:
            move = chess.Move.from_uci(uci_str)
        except ValueError as exc:
            raise HTTPException(
                status_code=400, detail=f"Invalid UCI move '{uci_str}': {exc}"
            )
        # Older clients could continue past a claimable draw. Accept their
        # legal histories and apply our auto-claim policy to the final position.
        if board.is_game_over() or move not in board.legal_moves:
            raise HTTPException(status_code=400, detail=f"Illegal move '{uci_str}'")
        board.push(move)

    return board


class PositionRequest(EngineMoveRequest):
    include_premoves: bool = False


def premove_options(board: chess.Board) -> List[str]:
    """Replies legal after at least one opponent move, including recaptures."""
    replies = set()
    for move in board.generate_legal_moves():
        board.push(move)
        try:
            if not engine_search.game_outcome(board):
                replies.update(reply.uci() for reply in board.generate_legal_moves())
        finally:
            board.pop()
    return sorted(replies)


@app.post("/api/position")
def position(req: PositionRequest):
    """Use the same chess rules for the browser and the engine."""
    board = replay(req)
    san = None
    if board.move_stack:
        last = board.pop()
        san = board.san(last)
        board.push(last)
    outcome = engine_search.game_outcome(board)
    result = {
        "fen": board.fen(),
        "san": san,
        "legal": [] if outcome else [move.uci() for move in board.legal_moves],
        "check": board.is_check(),
        "draw_on_timeout": board.has_insufficient_material(not board.turn),
        "result": outcome.result() if outcome else "*",
        "reason": outcome.termination.name.lower().replace("_", " ") if outcome else "",
    }
    if isinstance(req, PositionRequest) and req.include_premoves:
        result["premoves"] = [] if outcome else premove_options(board)
    return result


@app.post("/api/engine-move", response_model=EngineMoveResponse)
async def engine_move(req: EngineMoveRequest, request: Request = None) -> EngineMoveResponse:
    if req.bot not in _bots:
        raise HTTPException(status_code=503, detail="NNUE v2 requires the native engine")
    board = replay(req)
    outcome = engine_search.game_outcome(board)
    if outcome:
        return EngineMoveResponse(
            bot=req.bot,
            uci=None,
            san=None,
            fen=board.fen(),
            turn="white" if board.turn == chess.WHITE else "black",
            is_check=board.is_check(),
            is_game_over=True,
            result=outcome.result(),
            reason=outcome.termination.name.lower().replace("_", " "),
            info=None,
        )

    # Aborting fetch cannot kill a Python thread. Signal the running search
    # so undo, restart and closed tabs release the shared engine promptly.
    stopped = threading.Event()
    task = asyncio.create_task(asyncio.to_thread(
        _run_search, board, req.depth, stopped.is_set, req.bot
    ))
    try:
        while not task.done():
            await asyncio.wait([task], timeout=0.15)
            if not task.done() and request and await request.is_disconnected():
                raise HTTPException(status_code=499, detail="Client disconnected")
        return EngineMoveResponse(bot=req.bot, **task.result())
    except engine_search.SearchStopped:
        raise HTTPException(status_code=499, detail="Client disconnected")
    finally:
        stopped.set()
        task.cancel()


WEB = Path(__file__).parent / "web"


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
@app.get("/index.html", response_class=HTMLResponse, include_in_schema=False)
def homepage():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    available = " ".join(bot for bot in ("nnue-v2", "nnue-v3", "classical") if bot in _bots)
    return html.replace('data-default-bot="nnue-v2"',
                        f'data-default-bot="{DEFAULT_BOT}" data-bots="{available}"')


# Keep API and documentation routes ahead of the web client.
app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
