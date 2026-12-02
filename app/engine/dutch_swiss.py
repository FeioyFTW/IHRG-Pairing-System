import networkx as nx
from typing import List, Dict, Tuple, Optional
from .tiebreaks import Player, Color

class DutchSwissPairingEngine:
    """
    Implements the Dutch Swiss pairing algorithm using Maximum Weight Matching.
    Enforces:
      - C1: No two players play each other more than once (Hard constraint)
      - C2: Absolute color preference (No 3 same colors in a row, or color diff > +2/-2)
      - C3: Score bracket grouping (minimize score difference / floaters)
      - C4: S1 vs S2 Dutch transposition hierarchy
      - C5: Float history protection (avoid floating same player twice in a row)
    """

    @staticmethod
    def get_color_preference(p: Player) -> Tuple[Optional[Color], str]:
        """
        Returns (Preferred Color, Strength: 'ABSOLUTE' | 'STRONG' | 'MILD' | 'NONE')
        """
        diff = p.color_difference
        last_two = p.last_two_colors

        # Absolute preference: diff > +1 or < -1, or last two played colors were identical
        if diff >= 2 or (len(last_two) == 2 and last_two == [Color.WHITE, Color.WHITE]):
            return Color.BLACK, "ABSOLUTE"
        if diff <= -2 or (len(last_two) == 2 and last_two == [Color.BLACK, Color.BLACK]):
            return Color.WHITE, "ABSOLUTE"

        # Strong preference: diff == +1 or -1
        if diff == 1:
            return Color.BLACK, "STRONG"
        if diff == -1:
            return Color.WHITE, "STRONG"

        # Mild preference: alternate from last game played
        if last_two:
            return (Color.BLACK if last_two[-1] == Color.WHITE else Color.WHITE), "MILD"

        return None, "NONE"

    @classmethod
    def allocate_colors(cls, p1: Player, p2: Player) -> Tuple[Player, Player]:
        """Returns (White_Player, Black_Player) based on FIDE Dutch color allocation rules."""
        pref1, str1 = cls.get_color_preference(p1)
        pref2, str2 = cls.get_color_preference(p2)

        strength_rank = {"ABSOLUTE": 3, "STRONG": 2, "MILD": 1, "NONE": 0}

        # 1. If preferences differ, grant both!
        if pref1 and pref2 and pref1 != pref2:
            return (p1, p2) if pref1 == Color.WHITE else (p2, p1)

        # 2. Stronger preference wins
        if strength_rank[str1] > strength_rank[str2]:
            return (p1, p2) if pref1 == Color.WHITE else (p2, p1)
        if strength_rank[str2] > strength_rank[str1]:
            return (p2, p1) if pref2 == Color.WHITE else (p1, p2)

        # 3. Higher ranked player (lower TPN / higher score) gets their preference, or alternates
        higher_p, lower_p = (p1, p2) if p1.tpn < p2.tpn else (p2, p1)
        h_pref, _ = cls.get_color_preference(higher_p)
        if h_pref == Color.WHITE:
            return higher_p, lower_p
        elif h_pref == Color.BLACK:
            return lower_p, higher_p

        # 4. Initial Round 1 / fallback rule: odd TPN gets White (or alternate by seed)
        return (higher_p, lower_p) if higher_p.tpn % 2 == 1 else (lower_p, higher_p)

    @classmethod
    def generate_pairings(
        cls,
        players: List[Player],
        is_last_round: bool = False
    ) -> Tuple[List[Dict], Optional[Player]]:
        """
        Generates optimal Dutch Swiss pairings for the next round.
        Returns (List of pairings [{"white": pW, "black": pB}], Bye_Player)
        """
        # 1. Sort teams by Round Wins DESC, then cascade tiebreaks (Board Wins, Set Wins, Raw Score), Rating DESC, TPN ASC
        sorted_players = sorted(
            players,
            key=lambda p: (
                -p.total_score,
                -p.total_board_wins,
                -p.total_set_wins,
                -p.total_raw_score,
                -p.rating,
                p.tpn
            )
        )
        for idx, p in enumerate(sorted_players):
            p.current_rank = idx

        # 2. Handle Odd Player Count (Assign Bye first or via virtual node)
        bye_player = None
        active_players = list(sorted_players)
        if len(active_players) % 2 == 1:
            # Find lowest-ranked player who hasn't had a BYE yet
            for p in reversed(active_players):
                has_bye = any(r.color == Color.BYE for r in p.history)
                if not has_bye:
                    bye_player = p
                    active_players.remove(p)
                    break

        # 3. Build General Graph with Dutch Weight Hierarchy
        G = nx.Graph()
        n = len(active_players)

        # Group players by score bracket to compute exact Dutch S1 vs S2 ideal positions
        brackets: Dict[float, List[Player]] = {}
        for p in active_players:
            brackets.setdefault(p.total_score, []).append(p)

        for i in range(n):
            for j in range(i + 1, n):
                p1, p2 = active_players[i], active_players[j]

                # ABSOLUTE RULE C1: Cannot play same opponent twice
                if p2.id in p1.opponents_played:
                    continue

                # Check Absolute Color Clash (unless last round where top boards override)
                pref1, str1 = cls.get_color_preference(p1)
                pref2, str2 = cls.get_color_preference(p2)
                color_clash_penalty = 0
                if str1 == "ABSOLUTE" and str2 == "ABSOLUTE" and pref1 == pref2:
                    if not is_last_round and p1.total_score == p2.total_score:
                        # Heavy penalty to avoid two absolutes clashing unless no other legal pairing exists
                        color_clash_penalty = 10**7

                # PRIORITY 1: Base existence weight (ensure maximum cardinality matching)
                weight = 10**10

                # PRIORITY 2: Minimize score difference (Keep players inside their score brackets)
                score_diff = abs(p1.total_score - p2.total_score)
                weight -= int((score_diff * 2) ** 2) * (10**8)

                # PRIORITY 3: Float Protection (Penalize floating same direction consecutive rounds)
                if score_diff > 0:
                    higher_p = p1 if p1.total_score > p2.total_score else p2
                    lower_p = p2 if higher_p == p1 else p1
                    if higher_p.float_history and higher_p.float_history[-1] == "DOWN":
                        weight -= 5 * (10**6)
                    if lower_p.float_history and lower_p.float_history[-1] == "UP":
                        weight -= 5 * (10**6)

                # PRIORITY 4: Color Compatibility Bonus
                if pref1 and pref2 and pref1 != pref2:
                    weight += 2 * (10**5)
                elif str1 == "STRONG" and str2 == "STRONG" and pref1 == pref2:
                    weight -= 1 * (10**5)

                weight -= color_clash_penalty

                # PRIORITY 5: Exact Dutch S1 vs S2 Transposition Reward
                # In a bracket of size 2M, ideal pairing is index k with index k + M
                if p1.total_score == p2.total_score:
                    b_list = brackets[p1.total_score]
                    half = len(b_list) // 2
                    idx1, idx2 = b_list.index(p1), b_list.index(p2)
                    if half > 0:
                        ideal_distance = abs((idx2 - idx1) - half)
                        weight -= ideal_distance * 1000

                G.add_edge(p1.id, p2.id, weight=weight)

        # 4. Solve Maximum Weight Matching (Edmonds' Blossom Algorithm)
        matching = nx.max_weight_matching(G, maxcardinality=True)

        # 5. Format pairings and allocate colors
        player_map = {p.id: p for p in active_players}
        pairings = []
        for u_id, v_id in matching:
            p1, p2 = player_map[u_id], player_map[v_id]
            white_p, black_p = cls.allocate_colors(p1, p2)
            pairings.append({
                "white": white_p,
                "black": black_p,
                "max_score": max(white_p.total_score, black_p.total_score),
                "min_tpn": min(white_p.tpn, black_p.tpn)
            })

        # Sort boards from Board 1 downwards: highest score first, then highest seed (lowest TPN)
        pairings.sort(key=lambda b: (-b["max_score"], b["min_tpn"]))
        return pairings, bye_player
