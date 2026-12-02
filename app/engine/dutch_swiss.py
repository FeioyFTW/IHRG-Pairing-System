import networkx as nx
from typing import List, Dict, Tuple, Optional, Any
from .tiebreaks import Player, Color, TiebreakEngine

class DutchSwissPairingEngine:
    """
    Implements the Dutch Swiss pairing algorithm using Maximum Weight Matching.
    """

    @staticmethod
    def get_color_preference(p: Player) -> Tuple[Optional[Color], str]:
        diff = p.color_difference
        last_two = p.last_two_colors

        if diff >= 2 or (len(last_two) == 2 and last_two == [Color.WHITE, Color.WHITE]):
            return Color.BLACK, "ABSOLUTE"
        if diff <= -2 or (len(last_two) == 2 and last_two == [Color.BLACK, Color.BLACK]):
            return Color.WHITE, "ABSOLUTE"

        if diff == 1:
            return Color.BLACK, "STRONG"
        if diff == -1:
            return Color.WHITE, "STRONG"

        if last_two:
            return (Color.BLACK if last_two[-1] == Color.WHITE else Color.WHITE), "MILD"

        return None, "NONE"

    @classmethod
    def allocate_colors(cls, p1: Player, p2: Player) -> Tuple[Player, Player]:
        pref1, str1 = cls.get_color_preference(p1)
        pref2, str2 = cls.get_color_preference(p2)

        strength_rank = {"ABSOLUTE": 3, "STRONG": 2, "MILD": 1, "NONE": 0}

        if pref1 and pref2 and pref1 != pref2:
            return (p1, p2) if pref1 == Color.WHITE else (p2, p1)

        if strength_rank[str1] > strength_rank[str2]:
            return (p1, p2) if pref1 == Color.WHITE else (p2, p1)
        if strength_rank[str2] > strength_rank[str1]:
            return (p2, p1) if pref2 == Color.WHITE else (p1, p2)

        higher_p, lower_p = (p1, p2) if p1.tpn < p2.tpn else (p2, p1)
        h_pref, _ = cls.get_color_preference(higher_p)
        if h_pref == Color.WHITE:
            return higher_p, lower_p
        elif h_pref == Color.BLACK:
            return lower_p, higher_p

        return (higher_p, lower_p) if higher_p.tpn % 2 == 1 else (lower_p, higher_p)

    @classmethod
    def generate_pairings(
        cls,
        players: List[Player],
        tiebreak_configs: Optional[List[Dict[str, Any]]] = None,
        is_last_round: bool = False
    ) -> Tuple[List[Dict], Optional[Player]]:
        all_players_map = {p.id: p for p in players}

        # 1. Sort teams by Round Wins DESC, then configured directional tiebreaks, then Random Seed (TPN ASC)
        if tiebreak_configs:
            sorted_players = sorted(
                players,
                key=lambda p: (
                    p.total_score,
                    *TiebreakEngine.calculate_sort_key(p, all_players_map, tiebreak_configs),
                    -p.tpn
                ),
                reverse=True
            )
        else:
            sorted_players = sorted(
                players,
                key=lambda p: (-p.total_score, -p.total_board_wins, -p.total_set_wins, p.total_raw_score, p.tpn)
            )

        for idx, p in enumerate(sorted_players):
            p.current_rank = idx

        # 2. Handle Odd Team Count (Assign Bye to lowest ranked team without a prior Bye)
        bye_player = None
        active_players = list(sorted_players)
        if len(active_players) % 2 == 1:
            for p in reversed(active_players):
                has_bye = any(r.color == Color.BYE for r in p.history)
                if not has_bye:
                    bye_player = p
                    active_players.remove(p)
                    break

        # 3. Build General Graph with Dutch Weight Hierarchy
        G = nx.Graph()
        n = len(active_players)

        brackets: Dict[float, List[Player]] = {}
        for p in active_players:
            brackets.setdefault(p.total_score, []).append(p)

        for i in range(n):
            for j in range(i + 1, n):
                p1, p2 = active_players[i], active_players[j]

                if p2.id in p1.opponents_played:
                    continue

                pref1, str1 = cls.get_color_preference(p1)
                pref2, str2 = cls.get_color_preference(p2)
                color_clash_penalty = 0
                if str1 == "ABSOLUTE" and str2 == "ABSOLUTE" and pref1 == pref2:
                    if not is_last_round and p1.total_score == p2.total_score:
                        color_clash_penalty = 10**7

                weight = 10**10

                score_diff = abs(p1.total_score - p2.total_score)
                weight -= int((score_diff * 2) ** 2) * (10**8)

                if score_diff > 0:
                    higher_p = p1 if p1.total_score > p2.total_score else p2
                    lower_p = p2 if higher_p == p1 else p1
                    if higher_p.float_history and higher_p.float_history[-1] == "DOWN":
                        weight -= 5 * (10**6)
                    if lower_p.float_history and lower_p.float_history[-1] == "UP":
                        weight -= 5 * (10**6)

                if pref1 and pref2 and pref1 != pref2:
                    weight += 2 * (10**5)
                elif str1 == "STRONG" and str2 == "STRONG" and pref1 == pref2:
                    weight -= 1 * (10**5)

                weight -= color_clash_penalty

                if p1.total_score == p2.total_score:
                    b_list = brackets[p1.total_score]
                    half = len(b_list) // 2
                    idx1, idx2 = b_list.index(p1), b_list.index(p2)
                    if half > 0:
                        ideal_distance = abs((idx2 - idx1) - half)
                        weight -= ideal_distance * 1000

                G.add_edge(p1.id, p2.id, weight=weight)

        matching = nx.max_weight_matching(G, maxcardinality=True)

        player_map = {p.id: p for p in active_players}
        pairings = []
        for u_id, v_id in matching:
            p1, p2 = player_map[u_id], player_map[v_id]
            hall_a, hall_b = cls.allocate_colors(p1, p2)
            pairings.append({
                "white": hall_a,
                "black": hall_b,
                "max_score": max(hall_a.total_score, hall_b.total_score),
                "min_tpn": min(hall_a.tpn, hall_b.tpn)
            })

        pairings.sort(key=lambda b: (-b["max_score"], b["min_tpn"]))
        return pairings, bye_player
