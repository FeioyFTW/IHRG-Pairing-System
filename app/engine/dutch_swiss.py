import itertools
import networkx as nx
from typing import List, Dict, Any, Tuple, Optional, Iterator, Set
from app.engine.tiebreaks import Player, Color, TiebreakEngine


class _SearchLimit(Exception):
    """The bracket search took too many steps; the caller falls back to the global matching."""


class _DutchRound:
    """
    Pairs one round bracket by bracket, following the FIDE Dutch system (C.04.3):

    - Score brackets are paired from the top down. Players who can't be paired in their own
      bracket move down (MDPs, "down-floaters") and are paired first in the next bracket.
    - MDP pairing: the highest MDP plays the highest resident it can play, the next MDP the next
      one, and so on (S1 = MDPs, S2 = residents, transpositions of S2 in order).
    - The residents left over are paired top half (S1) against bottom half (S2): 1v5, 2v6, ...
      with transpositions of S2, then exchanges between S1 and S2. Whoever is left at the bottom
      of S2 floats down.
    - A candidate is only accepted if everyone below can still be paired (no rematches).
    - Quality, in order: fewest down-floaters, float the lowest scores, then (if use_colours)
      colour preferences, then players who floated the same way last round. Ties go to the
      first candidate in the order above.
    """

    MAX_CANDIDATES = 3000      # candidates compared per bracket and down-floater count
    MAX_NODES = 400_000        # search steps per round before giving up

    def __init__(self, ranked: List[Player], all_players: Dict[str, Player], use_colours: bool):
        self.rank = {p.id: i for i, p in enumerate(ranked)}
        self.use_colours = use_colours
        self.played = {p.id: p.opponents_played for p in ranked}
        self.pref = {p.id: self._colour_preference(p) for p in ranked}
        self.last_float = {p.id: self._last_float(p, all_players) for p in ranked}
        self.complete_cache: Dict[frozenset, bool] = {}
        self.nodes = 0

    # ----- helpers -----

    def _order(self, p: Player):
        return (-p.total_score, self.rank[p.id])

    def _tick(self):
        self.nodes += 1
        if self.nodes > self.MAX_NODES:
            raise _SearchLimit()

    def compatible(self, a: Player, b: Player) -> bool:
        return b.id not in self.played[a.id] and a.id not in self.played[b.id]

    def can_complete(self, group: List[Player]) -> bool:
        """True if these players can all be paired with each other without a rematch."""
        if len(group) % 2:
            return False
        key = frozenset(p.id for p in group)
        if key not in self.complete_cache:
            G = nx.Graph()
            G.add_nodes_from(key)
            for a, b in itertools.combinations(group, 2):
                if self.compatible(a, b):
                    G.add_edge(a.id, b.id)
            self.complete_cache[key] = len(nx.max_weight_matching(G, maxcardinality=True)) * 2 == len(group)
        return self.complete_cache[key]

    @staticmethod
    def _colour_preference(p: Player) -> Tuple[Optional[Color], int]:
        """(preferred colour, strength): 3 absolute, 2 strong, 1 mild, 0 none (FIDE A.6)."""
        played = [r.color for r in p.history if r.color in (Color.WHITE, Color.BLACK) and not r.is_forfeit]
        if not played:
            return None, 0
        diff = sum(1 if c == Color.WHITE else -1 for c in played)
        last_two_same = len(played) >= 2 and played[-1] == played[-2]
        if diff > 1 or (last_two_same and played[-1] == Color.WHITE):
            return Color.BLACK, 3
        if diff < -1 or (last_two_same and played[-1] == Color.BLACK):
            return Color.WHITE, 3
        if diff == 1:
            return Color.BLACK, 2
        if diff == -1:
            return Color.WHITE, 2
        return (Color.BLACK if played[-1] == Color.WHITE else Color.WHITE), 1

    @staticmethod
    def _last_float(p: Player, all_players: Dict[str, Player]) -> Optional[str]:
        """'DOWN' or 'UP' if the player floated in their latest round, else None. A BYE or a
        forfeit win counts as a down-float."""
        if not p.history:
            return None
        last = max(p.history, key=lambda r: r.round_num)
        if last.opponent_id is None or last.outcome == "BYE":
            return "DOWN"
        opp = all_players.get(last.opponent_id)
        if opp is None:
            return "DOWN" if last.is_forfeit else None
        mine = sum(r.score_earned for r in p.history if r.round_num < last.round_num)
        theirs = sum(r.score_earned for r in opp.history if r.round_num < last.round_num)
        if mine > theirs:
            return "DOWN"
        if mine < theirs:
            return "UP"
        return None

    # ----- the round -----

    def pair(self, active: List[Player]) -> Optional[List[Tuple[Player, Player]]]:
        scores = sorted({p.total_score for p in active}, reverse=True)
        brackets = [sorted([p for p in active if p.total_score == s], key=self._order) for s in scores]
        pairs: List[Tuple[Player, Player]] = []
        mdps: List[Player] = []
        for i, residents in enumerate(brackets):
            below = [p for b in brackets[i + 1:] for p in b]
            result = self.pair_bracket(mdps, residents, below, last=(i == len(brackets) - 1))
            if result is None:
                return None
            bracket_pairs, floaters = result
            pairs.extend(bracket_pairs)
            mdps = sorted(floaters, key=self._order)
        return pairs if not mdps else None

    def pair_bracket(self, mdps: List[Player], residents: List[Player], below: List[Player], last: bool):
        members = mdps + residents
        n = len(members)
        scores_low_first = sorted(p.total_score for p in members)
        for k in range(n % 2, n + 1, 2):          # k = how many float down from this bracket
            if last and k:
                break
            best = None
            floor = (sum(scores_low_first[:k]),) + (0,) * 5   # best quality possible for this k
            seen = 0
            try:
                for cand_pairs, unpaired in self.candidates(mdps, residents, (n - k) // 2):
                    seen += 1
                    q = self.quality(cand_pairs, unpaired)
                    if best is None or q < best[0]:
                        if last and unpaired:
                            continue
                        if not last and not self.can_complete(unpaired + below):
                            continue
                        best = (q, cand_pairs, unpaired)
                        if q == floor:
                            break
                    if best is not None and seen >= self.MAX_CANDIDATES:
                        break
            except _SearchLimit:
                if best is None:
                    raise
            if best is not None:
                return best[1], best[2]
        return None

    def candidates(self, mdps: List[Player], residents: List[Player], num_pairs: int) -> Iterator:
        """Every way to make num_pairs pairs in the bracket, in FIDE Dutch order."""
        M = len(mdps)
        for m1 in range(min(M, num_pairs, len(residents)), -1, -1):
            for s1_idx in itertools.combinations(range(M), m1):       # highest MDPs first
                s1 = [mdps[i] for i in s1_idx]
                limbo = [mdps[i] for i in range(M) if i not in s1_idx]
                for mdp_pairs, used in self._assign(s1, residents, 0, (), lower_only=False):
                    rest = sorted(limbo + [p for p in residents if p.id not in used], key=self._order)
                    remaining = num_pairs - m1
                    if 2 * remaining > len(rest):
                        continue
                    for rem_pairs, unpaired in self._homogeneous(rest, remaining):
                        yield mdp_pairs + rem_pairs, unpaired

    def _assign(self, s1: List[Player], pool: List[Player], i: int, used: tuple, lower_only: bool):
        """Pair s1[i], s1[i+1], ... with players from pool, trying pool in order (transpositions)."""
        if i == len(s1):
            yield [], set(used)
            return
        a = s1[i]
        for b in pool:
            if b.id in used:
                continue
            if lower_only and self.rank[b.id] < self.rank[a.id]:
                continue
            self._tick()
            if self.compatible(a, b):
                for more, u in self._assign(s1, pool, i + 1, used + (b.id,), lower_only):
                    yield [(a, b)] + more, u

    def _homogeneous(self, rest: List[Player], num_pairs: int):
        """Pair num_pairs pairs within rest: S1 = top num_pairs, S2 = the others. Transpositions
        of S2 first, then exchanges between S1 and S2 (fewest players moved, smallest rank
        difference first)."""
        if num_pairs == 0:
            yield [], list(rest)
            return
        n = len(rest)
        base_s1 = list(range(num_pairs))
        base_s2 = list(range(num_pairs, n))
        for c in range(0, min(num_pairs, n - num_pairs) + 1):
            swaps = [(out, inn) for out in itertools.combinations(base_s1, c)
                     for inn in itertools.combinations(base_s2, c)]
            swaps.sort(key=lambda s: (sum(s[1]) - sum(s[0]), [-x for x in s[0]], list(s[1])))
            for out, inn in swaps:
                s1_idx = sorted((set(base_s1) - set(out)) | set(inn))
                s1 = [rest[i] for i in s1_idx]
                s2 = [rest[i] for i in range(n) if i not in s1_idx]
                for pairs, used in self._assign(s1, s2, 0, (), lower_only=True):
                    yield pairs, [p for p in s2 if p.id not in used]

    def quality(self, pairs: List[Tuple[Player, Player]], unpaired: List[Player]) -> tuple:
        """Lower is better. (score floated down, absolute / any / strong colour conflicts,
        repeat down-floaters, repeat up-floaters)."""
        floated = sum(p.total_score for p in unpaired)
        c_abs = c_all = c_strong = 0
        if self.use_colours:
            for a, b in pairs:
                (ca, sa), (cb, sb) = self.pref[a.id], self.pref[b.id]
                if ca is not None and ca == cb:
                    c_all += 1
                    weaker = min(sa, sb)
                    if weaker == 3:
                        c_abs += 1
                    elif weaker == 2:
                        c_strong += 1
        rep_down = sum(1 for p in unpaired if self.last_float[p.id] == "DOWN")
        rep_up = 0
        for a, b in pairs:
            if a.total_score != b.total_score:
                low = a if a.total_score < b.total_score else b
                if self.last_float[low.id] == "UP":
                    rep_up += 1
        return (floated, c_abs, c_all, c_strong, rep_down, rep_up)


class DutchSwissPairingEngine:
    """
    FIDE Dutch Swiss team pairing engine.

    Pairs bracket by bracket as the FIDE Dutch system does (see _DutchRound): down-floaters
    play the highest available team of the next score group, the rest pair top half against
    bottom half. If no pairing without rematches exists (more rounds than the field allows) or
    the search runs too long, it falls back to a global maximum-cardinality blossom matching.
    """

    @classmethod
    def generate_pairings(
        cls,
        players: List[Player],
        tiebreak_configs: Optional[List[Dict[str, Any]]] = None,
        is_last_round: bool = False,
        use_colours: bool = True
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

        # 3. FIDE Dutch: pair score brackets from the top down (down-floaters first).
        dutch_pairs = None
        try:
            dutch_pairs = _DutchRound(sorted_players, all_players_map, use_colours).pair(active_players)
        except _SearchLimit:
            dutch_pairs = None

        if dutch_pairs is not None:
            matching = [(a.id, b.id) for a, b in dutch_pairs]
        else:
            # 4. Fallback: global blossom matching (the previous method). Used when no pairing
            #    without rematches exists (e.g. more rounds than the field allows) or the
            #    bracket search ran too long.
            G = cls._build_pairing_graph(active_players, rank_index)
            matching = nx.max_weight_matching(G, maxcardinality=True)
            if len(matching) * 2 < len(active_players):
                G_fallback = cls._build_pairing_graph(active_players, rank_index, allow_repeat_fallback=True)
                matching = nx.max_weight_matching(G_fallback, maxcardinality=True)

        # 5. Convert matched pairs into ordered fixtures with Home/Away (White/Black) assignments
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
