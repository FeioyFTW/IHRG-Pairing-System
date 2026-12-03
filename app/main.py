import json
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
from app.engine.tiebreaks import Player, RoundRecord, BoardResult, Color, TiebreakEngine
from app.engine.dutch_swiss import DutchSwissPairingEngine

app = FastAPI(title="IHRG Team Swiss Tournament Engine")

STATE_FILE = Path(__file__).parent / "tournament_state.json"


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


@app.get("/")
def serve_ui():
    return FileResponse(Path(__file__).parent / "index.html")


@app.get("/state")
def load_saved_state():
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {"has_state": False}
    return {"has_state": False}


@app.post("/state")
def save_tournament_state(payload: Dict[str, Any]):
    STATE_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return {"status": "saved"}


@app.delete("/state")
def clear_tournament_state():
    if STATE_FILE.exists():
        STATE_FILE.unlink()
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
