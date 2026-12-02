from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
from app.engine.tiebreaks import Player, RoundRecord, BoardResult, Color, TiebreakEngine
from app.engine.dutch_swiss import DutchSwissPairingEngine

app = FastAPI(title="IHRG Team Swiss Tournament Engine")

class BoardResultInput(BaseModel):
    board_num: int
    legs_won: int
    legs_lost: int
    raw_score: float = 0.0
    opponent_raw_score: float = 0.0

class RoundRecordInput(BaseModel):
    round_num: int
    opponent_id: Optional[str]
    outcome: str  # "WIN", "DRAW", "LOSS", "BYE"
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

@app.get("/")
def serve_ui():
    return FileResponse(Path(__file__).parent / "index.html")

@app.post("/pair")
def generate_pairings(payload: PairingsRequest):
    engine_players = [_build_player(p) for p in payload.players]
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
