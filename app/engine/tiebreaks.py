from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from enum import Enum

class Color(str, Enum):
    WHITE = "W"   # In Team sports: "Home" / Team A
    BLACK = "B"   # In Team sports: "Away" / Team B
    BYE = "BYE"

@dataclass
class BoardResult:
    board_num: int
    legs_won: int
    legs_lost: int
    raw_score: float = 0.0
    opponent_raw_score: float = 0.0

    @property
    def is_board_win(self) -> float:
        if self.legs_won > self.legs_lost:
            return 1.0
        elif self.legs_won == self.legs_lost and self.legs_won > 0:
            return 0.5
        return 0.0

@dataclass
class RoundRecord:
    round_num: int
    opponent_id: Optional[str]  # None if BYE
    score_earned: float         # Round Win (Match Points): 1.0 for Round Win, 0.0 for Loss, 0.5 Draw
    color: Color                # Home (W) / Away (B) allocation
    is_forfeit: bool = False
    boards: List[BoardResult] = field(default_factory=list)
    # Direct summary metrics (auto-populated from boards if boards are provided, or keyed directly)
    custom_data: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        # If detailed 5v5 boards were submitted, automatically compute the rollup metrics!
        if self.boards:
            self.custom_data["board_wins"] = sum(b.is_board_win for b in self.boards)
            self.custom_data["set_wins"] = sum(b.legs_won for b in self.boards)
            self.custom_data["set_diff"] = sum(b.legs_won - b.legs_lost for b in self.boards)
            self.custom_data["total_score"] = sum(b.raw_score for b in self.boards)
        else:
            self.custom_data.setdefault("board_wins", 0.0)
            self.custom_data.setdefault("set_wins", 0.0)
            self.custom_data.setdefault("set_diff", 0.0)
            self.custom_data.setdefault("total_score", 0.0)

@dataclass
class Player:
    """Represents a Team (or Individual) in the Swiss Tournament."""
    id: str
    name: str
    rating: int = 1500
    title: str = ""
    tpn: int = 0  # Tournament Pairing Number (Seed)
    history: List[RoundRecord] = field(default_factory=list)
    float_history: List[str] = field(default_factory=list)

    @property
    def total_score(self) -> float:
        """Total Round Wins (Match Points)."""
        return sum(r.score_earned for r in self.history)

    @property
    def total_board_wins(self) -> float:
        return sum(float(r.custom_data.get("board_wins", 0.0)) for r in self.history)

    @property
    def total_set_wins(self) -> float:
        return sum(float(r.custom_data.get("set_wins", 0.0)) for r in self.history)

    @property
    def total_raw_score(self) -> float:
        return sum(float(r.custom_data.get("total_score", 0.0)) for r in self.history)

    @property
    def opponents_played(self) -> set:
        return {r.opponent_id for r in self.history if r.opponent_id is not None}

    @property
    def color_difference(self) -> int:
        whites = sum(1 for r in self.history if r.color == Color.WHITE and not r.is_forfeit)
        blacks = sum(1 for r in self.history if r.color == Color.BLACK and not r.is_forfeit)
        return whites - blacks

    @property
    def last_two_colors(self) -> List[Color]:
        played = [r.color for r in self.history if r.color in (Color.WHITE, Color.BLACK) and not r.is_forfeit]
        return played[-2:]


class TiebreakEngine:
    """
    Calculates customizable team & individual tiebreaks based on previous round records.
    Default Darts Cascade:
      1. Round Wins (Primary Score)
      2. Board Wins (custom_data['board_wins'])
      3. Set/Leg Wins (custom_data['set_wins'])
      4. Total Score (custom_data['total_score'])
    Plus optional Buchholz, Direct Encounter, or Opponent Board Wins.
    """

    @staticmethod
    def calculate_player_tiebreaks(
        player: Player,
        all_players: Dict[str, Player],
        tiebreak_configs: List[Dict[str, Any]]
    ) -> List[float]:
        results = []
        for config in tiebreak_configs:
            tb_type = config.get("type")

            if tb_type == "board_wins":
                val = player.total_board_wins
            elif tb_type == "set_wins":
                val = player.total_set_wins
            elif tb_type == "total_score":
                val = player.total_raw_score
            elif tb_type == "buchholz":
                val = TiebreakEngine._buchholz(
                    player, all_players,
                    cut_lowest=config.get("cut_lowest", 0),
                    cut_highest=config.get("cut_highest", 0)
                )
            elif tb_type == "buchholz_boards":
                # Sum of opponents' Board Wins
                val = TiebreakEngine._custom_metric(player, all_players, key="board_wins", mode="opponent_sum")
            elif tb_type == "sonneborn_berger":
                val = TiebreakEngine._sonneborn_berger(player, all_players)
            elif tb_type == "direct_encounter":
                val = TiebreakEngine._direct_encounter(player, all_players)
            elif tb_type == "custom_round_metric":
                val = TiebreakEngine._custom_metric(
                    player, all_players,
                    key=config.get("key", "board_wins"),
                    mode=config.get("mode", "sum")
                )
            else:
                val = 0.0

            results.append(round(val, 2))
        return results

    @staticmethod
    def _buchholz(player: Player, all_players: Dict[str, Player], cut_lowest: int = 0, cut_highest: int = 0) -> float:
        opp_scores = []
        for r in player.history:
            if r.opponent_id and r.opponent_id in all_players:
                opp_scores.append(all_players[r.opponent_id].total_score)
            else:
                opp_scores.append(player.total_score)
        opp_scores.sort()
        if cut_lowest > 0:
            opp_scores = opp_scores[cut_lowest:]
        if cut_highest > 0 and len(opp_scores) >= cut_highest:
            opp_scores = opp_scores[:-cut_highest]
        return sum(opp_scores)

    @staticmethod
    def _sonneborn_berger(player: Player, all_players: Dict[str, Player]) -> float:
        sb = 0.0
        for r in player.history:
            if r.opponent_id and r.opponent_id in all_players:
                sb += r.score_earned * all_players[r.opponent_id].total_score
        return sb

    @staticmethod
    def _direct_encounter(player: Player, all_players: Dict[str, Player]) -> float:
        my_score = player.total_score
        tied_opponents = {
            p_id for p_id, p in all_players.items()
            if p.total_score == my_score and p_id != player.id
        }
        return sum(r.score_earned for r in player.history if r.opponent_id in tied_opponents)

    @staticmethod
    def _custom_metric(player: Player, all_players: Dict[str, Player], key: str, mode: str) -> float:
        if mode == "sum":
            return sum(float(r.custom_data.get(key, 0.0)) for r in player.history)
        elif mode == "avg":
            vals = [float(r.custom_data.get(key, 0.0)) for r in player.history if key in r.custom_data]
            return sum(vals) / len(vals) if vals else 0.0
        elif mode == "opponent_sum":
            total = 0.0
            for r in player.history:
                if r.opponent_id and r.opponent_id in all_players:
                    opp = all_players[r.opponent_id]
                    total += sum(float(or_rec.custom_data.get(key, 0.0)) for or_rec in opp.history)
            return total
        return 0.0
