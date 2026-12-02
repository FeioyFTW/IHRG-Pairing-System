import networkx as nx
from typing import List, Dict, Any, Tuple, Optional
from app.engine.tiebreaks import Player, Color, TiebreakEngine


class DutchSwissPairingEngine:
    """
    FIDE Dutch Swiss Team Pairing Engine using Global Maximum-Cardinality Blossom Matching.
    Guarantees maximum possible pairings without repeat opponents by automatically
    backtracking/floating across score brackets when bottom brackets deadlock.
    """

    @classmethod
    def generate_pairings(
        cls,
        players: List[Player],
        tiebreak_configs: Optional[List[Dict[str, Any]]] = None,
        is_last_round: bool = False
    ) -> Tuple[List[Dict[str, Player]], Optional[Player]]:
        if tiebreak_configs is None:
            tiebreak_configs = []

        if len(players) < 2:
            return [], (players[0] if players else None)

        all_players_map = {p.id: p for p in players}

        # 1. Rank all players by: Total Round Points (DESC) -> Configured Tiebreaks -> TPN (ASC)
        sorted_players = sorted(
            players,
            key=lambda p: (
                p.total_score,
                *TiebreakEngine.calculate_sort_key(p, all_players_map, tiebreak_configs),
                -p.tpn
            ),
            reverse=True
        )

        # Map each player ID to their current rank index (0 = top seed in standings)
        rank_index = {p.id: idx for idx, p in enumerate(sorted_players)}

        # 2. If odd number of teams, select the BYE recipient FIRST
        #    Rule: Lowest-ranked team that hasn't received a BYE yet, such that the
        #    remaining even pool of teams has a valid complete matching.
        bye_player: Optional[Player] = None
        active_players = list(sorted_players)

        if len(active_players) % 2 == 1:
            bye_player, active_players = cls._select_bye_and_active_pool(
                sorted_players, rank_index
            )

        # 3. Build Global Undirected Graph over all active_players
        G = cls._build_pairing_graph(active_players, rank_index)

        # 4. Run Blossom Algorithm with maxcardinality=True!
        #    This forces networkx to pair ALL teams (backtracking across brackets if needed)
        matching = nx.max_weight_matching(G, maxcardinality=True)

        # 5. Fallback only if the tournament has exceeded Round-Robin length (e.g. Round 6 for 6 teams)
        #    and no complete non-repeat matching exists in graph theory.
        if len(matching) * 2 < len(active_players):
            G_fallback = cls._build_pairing_graph(active_players, rank_index, allow_repeat_fallback=True)
            matching = nx.max_weight_matching(G_fallback, maxcardinality=True)

        # 6. Convert matched edges into ordered fixtures with Home/Away (White/Black) assignments
        raw_pairs = []
        for u_id, v_id in matching:
            p1 = all_players_map[u_id]
            p2 = all_players_map[v_id]
            # Order p1 as higher-ranked team for clean table ordering
            if rank_index[p1.id] > rank_index[p2.id]:
                p1, p2 = p2, p1
            white_p, black_p = cls._assign_colors(p1, p2)
            raw_pairs.append({
                "top_rank": rank_index[p1.id],
                "max_score": max(p1.total_score, p2.total_score),
                "min_score": min(p1.total_score, p2.total_score),
                "white": white_p,
                "black": black_p
            })

        # Sort tables from highest score bracket / highest rank down to Table N
        raw_pairs.sort(key=lambda x: (-x["max_score"], -x["min_score"], x["top_rank"]))

        final_pairings = [
            {"white": item["white"], "black": item["black"]}
            for item in raw_pairs
        ]

        return final_pairings, bye_player

    @classmethod
    def _select_bye_and_active_pool(
        cls,
        sorted_players: List[Player],
        rank_index: Dict[str, int]
    ) -> Tuple[Player, List[Player]]:
        """
        Finds the lowest-ranked eligible BYE player whose removal leaves a solvable
        complete pairing for the remaining even number of players.
        """
        def had_bye(p: Player) -> bool:
            return any(r.color == Color.BYE or r.opponent_id is None for r in p.history)

        # Try candidates from bottom of standings upward (preferring those without a past BYE)
        candidates_no_bye = [p for p in reversed(sorted_players) if not had_bye(p)]
        candidates_with_bye = [p for p in reversed(sorted_players) if had_bye(p)]
        candidate_order = candidates_no_bye + candidates_with_bye

        for candidate in candidate_order:
            remaining = [p for p in sorted_players if p.id != candidate.id]
            G_test = cls._build_pairing_graph(remaining, rank_index)
            test_match = nx.max_weight_matching(G_test, maxcardinality=True)
            if len(test_match) * 2 == len(remaining):
                return candidate, remaining

        # Ultimate fallback if graph is over-constrained
        chosen = candidate_order[0]
        return chosen, [p for p in sorted_players if p.id != chosen.id]

    @classmethod
    def _build_pairing_graph(
        cls,
        active_players: List[Player],
        rank_index: Dict[str, int],
        allow_repeat_fallback: bool = False
    ) -> nx.Graph:
        G = nx.Graph()
        for p in active_players:
            G.add_node(p.id)

        # Group players by score bracket to compute Dutch Swiss S1 (top half) vs S2 (bottom half) targets
        brackets: Dict[float, List[Player]] = {}
        for p in active_players:
            brackets.setdefault(p.total_score, []).append(p)

        n = len(active_players)
        # Base weight MUST be large and strictly positive so max_weight_matching never drops an edge
        BASE_WEIGHT = 10_000_000.0

        for i in range(n):
            for j in range(i + 1, n):
                p1 = active_players[i]
                p2 = active_players[j]

                already_played = (p2.id in p1.opponents_played) or (p1.id in p2.opponents_played)
                if already_played and not allow_repeat_fallback:
                    # Hard C1 constraint: Do not add an edge if they already played
                    continue

                weight = BASE_WEIGHT

                if already_played and allow_repeat_fallback:
                    # Massive penalty if tournament has more rounds than teams (N-1)
                    weight -= 9_000_000.0

                # Priority 1: Minimize score difference (keep pairings inside the same score bracket)
                # Using quadratic penalty on score diff so 2 floats of 1-level beat 1 float of 2-levels
                score_diff = abs(p1.total_score - p2.total_score)
                weight -= (score_diff ** 2) * 100_000.0 + (score_diff * 10_000.0)

                # Priority 2: Dutch Swiss S1 vs S2 pairing order within the same score bracket
                if score_diff == 0:
                    group = brackets[p1.total_score]
                    m = len(group)
                    half = m // 2
                    idx1 = group.index(p1)
                    idx2 = group.index(p2)
                    if idx1 > idx2:
                        idx1, idx2 = idx2, idx1

                    if half > 0 and idx1 < half and idx2 >= half:
                        # Ideal Dutch Swiss pairing: idx1 in S1 paired with (idx1 + half) in S2
                        ideal_partner_idx = idx1 + half
                        transposition_dist = abs(idx2 - ideal_partner_idx)
                        weight += 2_000.0 - (transposition_dist * 50.0)
                    else:
                        # Both in S1 or both in S2 (requires bracket folding)
                        weight -= abs(idx1 - idx2) * 50.0
                else:
                    # When floating between brackets, prefer floating lower-ranked S1/S2 players
                    rank_dist = abs(rank_index[p1.id] - rank_index[p2.id])
                    weight -= rank_dist * 20.0

                # Priority 3: Float history penalty (avoid floating the same team twice in a row)
                if score_diff > 0:
                    if p1.float_history and p1.float_history[-1] in ("DOWN", "UP"):
                        weight -= 300.0
                    if p2.float_history and p2.float_history[-1] in ("DOWN", "UP"):
                        weight -= 300.0

                # Priority 4: Color / Home-Away compatibility bonus
                weight += cls._color_compatibility_bonus(p1, p2)

                G.add_edge(p1.id, p2.id, weight=weight)

        return G

    @staticmethod
    def _color_compatibility_bonus(p1: Player, p2: Player) -> float:
        # Reward pairs who have opposite color differences (one needs White/Hall A, one needs Black/Hall B)
        if (p1.color_difference > 0 and p2.color_difference < 0) or (p1.color_difference < 0 and p2.color_difference > 0):
            return 50.0
        if p1.color_difference == 0 or p2.color_difference == 0:
            return 25.0
        return 0.0

    @staticmethod
    def _assign_colors(p1: Player, p2: Player) -> Tuple[Player, Player]:
        # Assign White (Hall A) to the player with fewer White appearances
        if p1.color_difference < p2.color_difference:
            return p1, p2
        elif p2.color_difference < p1.color_difference:
            return p2, p1

        # Alternate from last round's color if tied on color difference
        p1_last = p1.last_two_colors[-1] if p1.last_two_colors else None
        p2_last = p2.last_two_colors[-1] if p2.last_two_colors else None
        if p1_last == Color.BLACK and p2_last != Color.BLACK:
            return p1, p2
        if p2_last == Color.BLACK and p1_last != Color.BLACK:
            return p2, p1

        # Default: higher-ranked (or lower TPN) takes White/Hall A
        return p1, p2
