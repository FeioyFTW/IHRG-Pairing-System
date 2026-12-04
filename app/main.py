import json
import os
from datetime import datetime, timezone
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
from app.engine.tiebreaks import Player, RoundRecord, BoardResult, Color, TiebreakEngine
from app.engine.dutch_swiss import DutchSwissPairingEngine

app = FastAPI(title="IHRG Team Swiss Tournament Engine")

STATE_FILE = Path(__file__).parent / "tournament_state.json"

# Server copy of the tournament file used by the app/pages/ frontend (see /state/tournament).
# Kept apart from STATE_FILE, which belongs to the original index.html and has another shape.
TOURNAMENT_FILE = Path(__file__).parent / "saved_tournament.json"
TOURNAMENT_FORMAT = "ihrg-swiss-tournament"
TOURNAMENT_FORMAT_VERSION = 1


class BoardResultInput(BaseModel):
    board_num: int
    legs_won: int
    legs_lost: int
    raw_score: float = 0.0
    opponent_raw_score: float = 0.0


class RoundRecordInput(BaseModel):
    round_num: int
    opponent_id: Optional[str]
    outcome: str  # "WIN", "LOSS", "BYE"
    score_earned: float
    color: str
    is_forfeit: bool = False
    boards: List[BoardResultInput] = Field(default_factory=list)
    custom_data: Dict[str, Any] = Field(default_factory=dict)


class PlayerInput(BaseModel):
    id: str
    name: str
    rating: int = 1500
    title: str = ""
    tpn: int
    history: List[RoundRecordInput] = Field(default_factory=list)


class PairingsRequest(BaseModel):
    players: List[PlayerInput]
    tiebreak_configs: List[Dict[str, Any]] = Field(default_factory=list)
    is_last_round: bool = False


class StandingsRequest(BaseModel):
    players: List[PlayerInput]
    tiebreak_configs: List[Dict[str, Any]]


def _build_player(p: PlayerInput) -> Player:
    history_records = [
        RoundRecord(
            round_num=r.round_num,
            opponent_id=r.opponent_id,
            outcome=r.outcome,
            score_earned=r.score_earned,
            color=Color(r.color),
            is_forfeit=r.is_forfeit,
            boards=[BoardResult(**b.model_dump()) for b in r.boards],
            custom_data=dict(r.custom_data)
        ) for r in p.history
    ]
    return Player(id=p.id, name=p.name, rating=p.rating, title=p.title, tpn=p.tpn, history=history_records)


def _max_allowed_rounds(num_players: int) -> int:
    if num_players < 2:
        return 0
    # Even N: N - 1 rounds for full round-robin without repeats.
    # Odd N: N rounds (each team plays N - 1 matches and sits out 1 BYE).
    return num_players - 1 if num_players % 2 == 0 else num_players


@app.get("/", include_in_schema=False)
def serve_landing_page():
    # The landing page is the Home page of the app/pages/ frontend.
    return RedirectResponse(url="/home", status_code=307)


# The original single-page UI, kept for internal debugging only.
@app.get("/index", include_in_schema=False)
def serve_ui():
    return FileResponse(Path(__file__).parent / "index.html")

# --- Frontend pages (app/pages/*.html) ---
PAGES_DIR = Path(__file__).parent / "pages"

@app.get("/home", include_in_schema=False)
def serve_home_page():
    return FileResponse(PAGES_DIR / "home.html")

@app.get("/setup", include_in_schema=False)
def serve_setup_page():
    return FileResponse(PAGES_DIR / "setup.html")

# Per-game default settings read by the Tournament Setup page.
@app.get("/default.json", include_in_schema=False)
def serve_game_defaults():
    return FileResponse(PAGES_DIR / "default.json", media_type="application/json")

# Shared script for the tournament .json file (save, load, server copy), used by several pages.
@app.get("/tournament-file.js", include_in_schema=False)
def serve_tournament_file_script():
    return FileResponse(PAGES_DIR / "tournament-file.js", media_type="text/javascript",
                        headers={"Cache-Control": "no-cache"})

@app.get("/pairing", include_in_schema=False)
def serve_pairing_page():
    return FileResponse(PAGES_DIR / "pairing.html")

@app.get("/results", include_in_schema=False)
def serve_results_page():
    return FileResponse(PAGES_DIR / "results.html")

# GET /standings serves the page; POST /standings (below) remains the standings API.
@app.get("/standings", include_in_schema=False)
def serve_standings_page():
    return FileResponse(PAGES_DIR / "standings.html")

def _read_json_file(path: Path) -> Optional[Any]:
    """The parsed contents of a saved JSON file, or None if it is missing or unreadable."""
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _write_json_file(path: Path, payload: Any) -> None:
    """Write JSON in one step: a temporary file first, then a rename over the old file, so a
    crash part-way through never leaves a half-written save."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


@app.get("/state")
def load_saved_state():
    data = _read_json_file(STATE_FILE)
    return data if data is not None else {"has_state": False}


@app.post("/state")
def save_tournament_state(payload: Dict[str, Any]):
    _write_json_file(STATE_FILE, payload)
    return {"status": "saved"}


@app.delete("/state")
def clear_tournament_state():
    if STATE_FILE.exists():
        STATE_FILE.unlink()
    return {"status": "cleared"}


# --- /state/tournament: the tournament file of the app/pages/ frontend ---
# The pages keep the whole tournament in one object (browser storage). They save it, wrapped as
#   {"format": "ihrg-swiss-tournament", "formatVersion": 1, "savedAt": ..., "reason": ...,
#    "tournament": {...}}
# to a .json file the organiser chooses, and POST the same object here as a server copy.

def _check_tournament_file(payload: Any) -> Dict[str, Any]:
    """Raise HTTP 400 unless payload is a tournament file this version can read."""
    if not isinstance(payload, dict) or payload.get("format") != TOURNAMENT_FORMAT:
        raise HTTPException(status_code=400, detail="Not an IHRG Swiss Manager tournament file.")
    version = payload.get("formatVersion")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise HTTPException(status_code=400, detail="The tournament file has no valid formatVersion.")
    if version > TOURNAMENT_FORMAT_VERSION:
        raise HTTPException(status_code=400, detail="The tournament file was saved by a newer version of the app.")
    tournament = payload.get("tournament")
    if not isinstance(tournament, dict):
        raise HTTPException(status_code=400, detail="The tournament file has no tournament in it.")
    if not isinstance(tournament.get("rounds", []), list):
        raise HTTPException(status_code=400, detail="The tournament file's rounds are damaged.")
    return payload


@app.get("/state/tournament")
def load_saved_tournament():
    """The last tournament file saved here, as {"has_state": true, "file": {...}}."""
    data = _read_json_file(TOURNAMENT_FILE)
    if not isinstance(data, dict) or data.get("format") != TOURNAMENT_FORMAT:
        return {"has_state": False}
    return {"has_state": True, "file": data}


@app.post("/state/tournament")
def save_tournament_file(payload: Dict[str, Any]):
    """Store the tournament file exactly as sent (after checking its format)."""
    _write_json_file(TOURNAMENT_FILE, _check_tournament_file(payload))
    rounds = payload["tournament"].get("rounds", [])
    return {
        "status": "saved",
        "serverTime": datetime.now(timezone.utc).isoformat(),
        "rounds": len(rounds),
        "committedRounds": sum(1 for r in rounds if isinstance(r, dict) and r.get("committed")),
    }


@app.delete("/state/tournament")
def clear_saved_tournament():
    if TOURNAMENT_FILE.exists():
        TOURNAMENT_FILE.unlink()
    return {"status": "cleared"}


@app.post("/pair")
def generate_pairings(payload: PairingsRequest):
    engine_players = [_build_player(p) for p in payload.players]
    n = len(engine_players)
    max_rounds = _max_allowed_rounds(n)
    rounds_played = max((len(p.history) for p in engine_players), default=0)

    if rounds_played >= max_rounds:
        raise HTTPException(
            status_code=400,
            detail=f"Maximum non-repeat rounds ({max_rounds}) reached for {n} participating halls."
        )

    pairings, bye_player = DutchSwissPairingEngine.generate_pairings(
        engine_players,
        tiebreak_configs=payload.tiebreak_configs,
        is_last_round=payload.is_last_round
    )
    output_pairings = []
    for table_num, match in enumerate(pairings, 1):
        w, b = match["white"], match["black"]
        output_pairings.append({
            "board": table_num,
            "white": {"id": w.id, "name": w.name, "score": w.total_score, "bw": w.total_board_wins},
            "black": {"id": b.id, "name": b.name, "score": b.total_score, "bw": b.total_board_wins}
        })
    return {
        "pairings": output_pairings,
        "bye": {"id": bye_player.id, "name": bye_player.name} if bye_player else None
    }


@app.post("/standings")
def calculate_standings(payload: StandingsRequest):
    all_players_map = {p.id: _build_player(p) for p in payload.players}
    sorted_players = sorted(
        all_players_map.values(),
        key=lambda p: (
            p.total_score,
            *TiebreakEngine.calculate_sort_key(p, all_players_map, payload.tiebreak_configs),
            -p.tpn
        ),
        reverse=True
    )
    standings = []
    for rank, p in enumerate(sorted_players, 1):
        tb_values = TiebreakEngine.calculate_player_tiebreaks(p, all_players_map, payload.tiebreak_configs)
        standings.append({
            "rank": rank,
            "id": p.id,
            "name": p.name,
            "tpn": p.tpn,
            "score": p.total_score,
            "tiebreaks": tb_values
        })
    return standings
