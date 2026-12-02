from app.engine.tiebreaks import Player, RoundRecord, Color, TiebreakEngine
from app.engine.dutch_swiss import DutchSwissPairingEngine

# 1. Create 4 players after 2 rounds with custom round data (e.g. "moves" or "game_points")
players = {
    "P1": Player(id="P1", name="Alice", rating=2100, tpn=1, history=[
        RoundRecord(1, "P3", 1.0, Color.WHITE, custom_data={"game_points": 3.0, "moves": 34}),
        RoundRecord(2, "P2", 0.5, Color.BLACK, custom_data={"game_points": 1.5, "moves": 50}),
    ]),
    "P2": Player(id="P2", name="Bob", rating=2050, tpn=2, history=[
        RoundRecord(1, "P4", 1.0, Color.BLACK, custom_data={"game_points": 2.0, "moves": 41}),
        RoundRecord(2, "P1", 0.5, Color.WHITE, custom_data={"game_points": 1.5, "moves": 50}),
    ]),
    "P3": Player(id="P3", name="Charlie", rating=1900, tpn=3, history=[
        RoundRecord(1, "P1", 0.0, Color.BLACK, custom_data={"game_points": 0.0, "moves": 34}),
        RoundRecord(2, "P4", 1.0, Color.WHITE, custom_data={"game_points": 3.0, "moves": 28}),
    ]),
    "P4": Player(id="P4", name="Diana", rating=1850, tpn=4, history=[
        RoundRecord(1, "P2", 0.0, Color.WHITE, custom_data={"game_points": 1.0, "moves": 41}),
        RoundRecord(2, "P3", 0.0, Color.BLACK, custom_data={"game_points": 0.0, "moves": 28}),
    ]),
}

# 2. User-defined custom tiebreak hierarchy
user_tiebreaks = [
    {"type": "direct_encounter"},
    {"type": "buchholz", "cut_lowest": 1},
    {"type": "custom_round_metric", "key": "game_points", "mode": "sum"}, # Uses custom round data!
    {"type": "most_blacks"}
]

# 3. Rank players dynamically using Score + Cascade Tiebreaks
standings = sorted(
    players.values(),
    key=lambda p: (
        p.total_score,
        *TiebreakEngine.calculate_player_tiebreaks(p, players, user_tiebreaks)
    ),
    reverse=True
)

for rank, p in enumerate(standings, 1):
    tbs = TiebreakEngine.calculate_player_tiebreaks(p, players, user_tiebreaks)
    print(f"#{rank} {p.name} | Score: {p.total_score} | Tiebreaks: {tbs}")
