from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from enum import Enum

class Color(str, Enum):
    WHITE = "W"   # Represents Hall A
    BLACK = "B"   # Represents Hall B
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
    opponent_id: Optional[str]
    # Status flags representing match outcome
    outcome: str                # "WIN", "DRAW", "LOSS", "BYE"
    score_earned: float         # Cached Round Points based on game rules
    color: Color
    is_forfeit: bool = False
    boards: List[BoardResult] = field(default_factory=list)
    custom_data: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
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
    id: str
    name: str
    rating: int = 1500
    title: str = ""
    tpn: int = 0
    history: List[RoundRecord] = field(default_factory=list)
    float_history: List[str] = field(default_factory=list)
    # Manual corrections from the Standings page, added on top of the values worked out from the
    # round results. score_adjustment is added to the round points; tiebreak_adjustments[i] is
    # added to tiebreak level i (a number, or a list per board for "first board wins").
    score_adjustment: float = 0.0
    tiebreak_adjustments: List[Any] = field(default_factory=list)

    @property
    def total_score(self) -> float:
        """Sum of configured Round/Match Points earned across all played rounds, plus any manual
        adjustment. Pairing brackets, Buchholz, Sonneborn-Berger and direct encounter all read
        this, so a manual change to round points counts everywhere."""
        earned = sum(r.score_earned for r in self.history)
        if self.score_adjustment:
            return round(earned + self.score_adjustment, 6)
        return earned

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
    Calculates customizable team tiebreaks and supports per-level ASC/DESC sort direction.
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
            elif tb_type in ("total_score", "remaining_score"):
                val = player.total_raw_score
            elif tb_type == "buchholz":
                val = TiebreakEngine._buchholz(
                    player, all_players,
                    cut_lowest=config.get("cut_lowest", 0),
                    cut_highest=config.get("cut_highest", 0)
                )
            elif tb_type == "buchholz_boards":
                val = TiebreakEngine._custom_metric(player, all_players, key="board_wins", mode="opponent_sum")
            elif tb_type == "sonneborn_berger":
                val = TiebreakEngine._sonneborn_berger(player, all_players)
            elif tb_type == "direct_encounter":
                val = TiebreakEngine._direct_encounter(player, all_players)
            elif tb_type == "first_board_wins":
                # A list: points on board 1, board 2, … padded to the most boards any hall has.
                boards = max((len(TiebreakEngine._board_points(p)) for p in all_players.values()), default=0)
                per_board = TiebreakEngine._board_points(player)
                per_board += [0.0] * (boards - len(per_board))
                results.append([round(v, 2) for v in per_board])
                continue
            elif tb_type == "custom_round_metric":
                val = TiebreakEngine._custom_metric(
                    player, all_players,
                    key=config.get("key", "board_wins"),
                    mode=config.get("mode", "sum")
                )
            else:
                val = 0.0

            results.append(round(val, 2))
        return TiebreakEngine._apply_adjustments(results, player.tiebreak_adjustments)

    @staticmethod
    def _apply_adjustments(values: List[Any], adjustments: List[Any]) -> List[Any]:
        """Add the manual adjustment for each tiebreak level (see Player.tiebreak_adjustments).
        A list value ("first board wins") takes a list adjustment, board by board; it keeps its
        length so every hall's sort key still lines up."""
        out = []
        for i, val in enumerate(values):
            adj = adjustments[i] if i < len(adjustments) else None
            if isinstance(val, list):
                if isinstance(adj, list):
                    val = [round(v + (adj[j] if j < len(adj) else 0.0), 2) for j, v in enumerate(val)]
            elif isinstance(adj, (int, float)) and not isinstance(adj, bool) and adj:
                val = round(val + adj, 2)
            out.append(val)
        return out

    @classmethod
    def calculate_sort_key(
        cls,
        player: Player,
        all_players: Dict[str, Player],
        tiebreak_configs: List[Dict[str, Any]]
    ) -> List[float]:
        raw_vals = cls.calculate_player_tiebreaks(player, all_players, tiebreak_configs)
        directional_vals = []
        for val, config in zip(raw_vals, tiebreak_configs):
            order = str(config.get("order", "desc")).lower()
            # A list (first_board_wins) becomes one key per board: board 1 first, then board 2, …
            # Every hall's list has the same length, so later tiebreaks still line up.
            for v in (val if isinstance(val, list) else [val]):
                directional_vals.append(-v if order == "asc" else v)
        return directional_vals

    @staticmethod
    def _buchholz(player: Player, all_players: Dict[str, Player], cut_lowest: int = 0, cut_highest: int = 0) -> float:
        opp_scores = []
        for r in player.history:
            if not r.opponent_id or r.outcome == "BYE":
                opp_scores.append(0.0)   # a BYE (no opponent) adds nothing
            elif r.opponent_id in all_players:
                opp_scores.append(all_players[r.opponent_id].total_score)
            else:
                # Opponent missing from the request (e.g. a withdrawn hall): own round points.
                opp_scores.append(player.total_score)
        opp_scores.sort()
        if cut_lowest > 0:
            opp_scores = opp_scores[cut_lowest:]
        if cut_highest > 0 and len(opp_scores) >= cut_highest:
            opp_scores = opp_scores[:-cut_highest]
        return sum(opp_scores)

    @staticmethod
    def _board_points(player: Player) -> List[float]:
        """Points on board 1, board 2, … added up over every round (win 1, draw 0.5, loss 0).

        Read from each round's custom_data["board_points"], a list in board order. Rounds
        without it add nothing.
        """
        totals: List[float] = []
        for r in player.history:
            points = r.custom_data.get("board_points")
            if not isinstance(points, list):
                continue
            for i, v in enumerate(points):
                try:
                    v = float(v)
                except (TypeError, ValueError):
                    continue
                if len(totals) <= i:
                    totals.extend([0.0] * (i + 1 - len(totals)))
                totals[i] += v
        return totals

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
