"""
OR-Tools CP-SAT solver implementation.
"""

from ortools.sat.python import cp_model

from orchamp.models import (
    FORFEIT_GAME_POINTS,
    ChampionshipState,
    CompletedMatch,
    Match,
    MatchResult,
    Rules,
    Scenario,
    Standing,
    calculate_points_from_completed_matches,
)
from orchamp.solver import (
    Constraint,
    MatchResultConstraint,
    NoForfeitConstraint,
    TeamMinPointsConstraint,
    TeamPositionConstraint,
)


def _compared(
    model: cp_model.CpModel,
    difference: cp_model.LinearExprT,
    name: str,
) -> tuple[cp_model.IntVar, cp_model.IntVar, cp_model.IntVar]:
    """
    BoolVars (positive, zero, negative) telling the sign of `difference`.
    """

    positive = model.new_bool_var(f"gt_{name}")
    zero = model.new_bool_var(f"eq_{name}")
    negative = model.new_bool_var(f"lt_{name}")
    model.add_exactly_one([positive, zero, negative])
    model.add(difference >= 1).only_enforce_if(positive)
    model.add(difference == 0).only_enforce_if(zero)
    model.add(difference <= -1).only_enforce_if(negative)
    return positive, zero, negative


def _all_of(
    model: cp_model.CpModel,
    literals: list[cp_model.LiteralT],
    name: str,
) -> cp_model.IntVar:
    """
    BoolVar true if and only if all `literals` are.
    """

    b = model.new_bool_var(name)
    model.add_bool_and(literals).only_enforce_if(b)
    model.add_bool_or([*(~lit for lit in literals), b])
    return b


class _SolutionCollector(cp_model.CpSolverSolutionCallback):
    """
    Collects multiple solutions.
    """

    def __init__(
        self,
        match_vars: dict[Match, dict[MatchResult, cp_model.IntVar]],
        team_points: dict[str, cp_model.IntVar],
        team_positions: dict[str, cp_model.IntVar],
        state: ChampionshipState,
        limit: int | None,
    ):
        super().__init__()
        self._match_vars = match_vars
        self._team_points = team_points
        self._team_positions = team_positions
        self._state = state
        self._limit = limit
        self.scenarios: list[Scenario] = []

    def on_solution_callback(self):
        if self._limit and len(self.scenarios) >= self._limit:
            self.StopSearch()
            return

        results = {}
        for match, outcome_vars in self._match_vars.items():
            for result, var in outcome_vars.items():
                if self.value(var) == 1:
                    results[match] = CompletedMatch(result=result)
                    break

        standings = []
        for team in self._state.teams:
            standings.append(
                Standing(
                    team_id=team.id,
                    points=self.value(self._team_points[team.id]),
                    position=self.value(self._team_positions[team.id]),
                )
            )

        standings.sort(key=lambda s: s.position)
        self.scenarios.append(Scenario(match_results=results, standings=standings))


class CpSatSolver:
    """
    Championship solver using Google OR-Tools CP-SAT.
    """

    def __init__(
        self,
        random_seed: int | None = None,
        num_workers: int | None = None,
    ):
        self._random_seed = random_seed
        self._num_workers = num_workers

    def _create_solver(self) -> cp_model.CpSolver:
        solver = cp_model.CpSolver()

        # Models are large (see `_add_position_variables`) but need little
        # search: presolve and probing take much longer than they save (most
        # of it on the products of game points).
        solver.parameters.cp_model_presolve = False
        solver.parameters.cp_model_probing_level = 0

        if self._random_seed is not None:
            solver.parameters.random_seed = self._random_seed

        if self._num_workers is not None:
            solver.parameters.num_workers = self._num_workers

        return solver

    def _calculate_base_points(
        self, team_id: str, state: ChampionshipState, rules: Rules
    ) -> int:
        """
        Calculate points from completed matches.
        """

        return calculate_points_from_completed_matches(
            team_id=team_id,
            completed_matches=state.completed_matches,
            rules=rules,
        )

    def _build_model(
        self,
        model: cp_model.CpModel,
        rules: Rules,
        state: ChampionshipState,
    ) -> tuple[
        dict[Match, dict[MatchResult, cp_model.IntVar]], dict[str, cp_model.IntVar]
    ]:
        """
        Build the core CP model.
        """

        # Variables: for each remaining match, boolean vars for each outcome
        match_vars: dict[Match, dict[MatchResult, cp_model.IntVar]] = {}

        for match in state.remaining_matches:
            match_vars[match] = {
                MatchResult.HOME_WIN: model.new_bool_var(
                    f"{match.home}_vs_{match.away}_home"
                ),
                MatchResult.DRAW: model.new_bool_var(
                    f"{match.home}_vs_{match.away}_draw"
                ),
                MatchResult.AWAY_WIN: model.new_bool_var(
                    f"{match.home}_vs_{match.away}_away"
                ),
                MatchResult.HOME_FORFEIT: model.new_bool_var(
                    f"{match.home}_vs_{match.away}_home_forfeit"
                ),
                MatchResult.AWAY_FORFEIT: model.new_bool_var(
                    f"{match.home}_vs_{match.away}_away_forfeit"
                ),
            }
            # Exactly one outcome per match
            model.add_exactly_one(list(match_vars[match].values()))

        # Team points calculation
        max_matches = len(state.teams) - 1  # Max matches per team in round-robin
        max_points = max_matches * max(
            rules.win_points,
            rules.draw_points,
            rules.loss_points,
            rules.forfeit_win_points,
            rules.forfeit_loss_points,
        )

        team_points: dict[str, cp_model.IntVar] = {}

        for team in state.teams:
            # Base points from completed matches
            base_points = self._calculate_base_points(
                team_id=team.id, state=state, rules=rules
            )

            # Points from remaining matches
            point_contributions = []
            for match in state.remaining_matches:
                if match.home == team.id:
                    # Team is home
                    point_contributions.append(
                        (match_vars[match][MatchResult.HOME_WIN], rules.win_points)
                    )
                    point_contributions.append(
                        (match_vars[match][MatchResult.DRAW], rules.draw_points)
                    )
                    point_contributions.append(
                        (match_vars[match][MatchResult.AWAY_WIN], rules.loss_points)
                    )
                    point_contributions.append(
                        (
                            match_vars[match][MatchResult.AWAY_FORFEIT],
                            rules.forfeit_win_points,
                        )
                    )
                    point_contributions.append(
                        (
                            match_vars[match][MatchResult.HOME_FORFEIT],
                            rules.forfeit_loss_points,
                        )
                    )
                elif match.away == team.id:
                    # Team is away
                    point_contributions.append(
                        (match_vars[match][MatchResult.AWAY_WIN], rules.win_points)
                    )
                    point_contributions.append(
                        (match_vars[match][MatchResult.DRAW], rules.draw_points)
                    )
                    point_contributions.append(
                        (match_vars[match][MatchResult.HOME_WIN], rules.loss_points)
                    )
                    point_contributions.append(
                        (
                            match_vars[match][MatchResult.HOME_FORFEIT],
                            rules.forfeit_win_points,
                        )
                    )
                    point_contributions.append(
                        (
                            match_vars[match][MatchResult.AWAY_FORFEIT],
                            rules.forfeit_loss_points,
                        )
                    )

            team_points[team.id] = model.new_int_var(
                0, base_points + max_points, f"points_{team.id}"
            )

            if point_contributions:
                model.add(
                    team_points[team.id]
                    == base_points
                    + sum(var * coef for var, coef in point_contributions)
                )
            else:
                model.add(team_points[team.id] == base_points)

        return match_vars, team_points

    def _points_for_team_in_match(
        self, is_home: bool, result: MatchResult, rules: Rules
    ) -> int:
        """
        Get points earned by a team given match result and whether they're home.
        """

        if is_home:
            if result == MatchResult.HOME_WIN:
                return rules.win_points
            elif result == MatchResult.DRAW:
                return rules.draw_points
            elif result == MatchResult.AWAY_WIN:
                return rules.loss_points
            elif result == MatchResult.AWAY_FORFEIT:
                return rules.forfeit_win_points
            elif result == MatchResult.HOME_FORFEIT:
                return rules.forfeit_loss_points
        else:
            if result == MatchResult.AWAY_WIN:
                return rules.win_points
            elif result == MatchResult.DRAW:
                return rules.draw_points
            elif result == MatchResult.HOME_WIN:
                return rules.loss_points
            elif result == MatchResult.HOME_FORFEIT:
                return rules.forfeit_win_points
            elif result == MatchResult.AWAY_FORFEIT:
                return rules.forfeit_loss_points

        return 0

    def _add_position_variables(
        self,
        model: cp_model.CpModel,
        state: ChampionshipState,
        team_points: dict[str, cp_model.IntVar],
        match_vars: dict[Match, dict[MatchResult, cp_model.IntVar]],
        rules: Rules,
    ) -> dict[str, cp_model.IntVar]:
        """
        Add position variables: by points, then the tiebreak of article 2.8
        (see step 4).
        """

        n_teams = len(state.teams)
        team_ids = [t.id for t in state.teams]
        pairs = [(t1, t2) for i, t1 in enumerate(team_ids) for t2 in team_ids[i + 1 :]]

        # Position variables
        team_positions: dict[str, cp_model.IntVar] = {}
        for team in state.teams:
            team_positions[team.id] = model.new_int_var(
                1, n_teams, f"position_{team.id}"
            )
        model.add_all_different(list(team_positions.values()))

        # Whether a team is ranked before another one. Ranking rules are
        # clauses on these literals, and a position is a count of teams before.
        before: dict[tuple[str, str], cp_model.LiteralT] = {}
        for t1, t2 in pairs:
            b = model.new_bool_var(f"before_{t1}_{t2}")
            model.add(team_positions[t1] < team_positions[t2]).only_enforce_if(b)
            model.add(team_positions[t2] < team_positions[t1]).only_enforce_if(~b)
            before[(t1, t2)] = b
            before[(t2, t1)] = ~b
        for t in team_ids:
            model.add(
                team_positions[t]
                == 1 + sum(before[(t2, t)] for t2 in team_ids if t2 != t)
            )

        # The match between two teams: (match, whether the first team is home).
        match_between: dict[tuple[str, str], tuple[Match, bool]] = {}
        for m in [*state.completed_matches, *state.remaining_matches]:
            match_between.setdefault((m.home, m.away), (m, True))
            match_between.setdefault((m.away, m.home), (m, False))

        # Step 1: Points t1 earns from its match against t2: a constant
        # (completed match), or an expression with its upper bound (remaining
        # match).
        h2h_points: dict[tuple[str, str], int | tuple[cp_model.LinearExprT, int]] = {}
        # Step 2: Game points t1 wins in its match against t2 (which are also
        # the game points t2 loses against t1): a constant (completed match), or
        # a BoolVar for a remaining match, meaning FORFEIT_GAME_POINTS if set
        # (t2 forfeits) and 0 otherwise: scores of remaining non-forfeit matches
        # are not modeled.
        h2h_game_won: dict[tuple[str, str], int | cp_model.IntVar] = {}

        for (t1, t2), (match, t1_is_home) in match_between.items():
            completed = state.completed_matches.get(match)

            if completed is not None:
                h2h_points[(t1, t2)] = self._points_for_team_in_match(
                    is_home=t1_is_home, result=completed.result, rules=rules
                )
            else:
                points = [
                    self._points_for_team_in_match(
                        is_home=t1_is_home, result=result, rules=rules
                    )
                    for result in match_vars[match]
                ]
                h2h_points[(t1, t2)] = (
                    cp_model.LinearExpr.weighted_sum(
                        list(match_vars[match].values()), points
                    ),
                    max(points),
                )

            if match in match_vars:
                h2h_game_won[(t1, t2)] = match_vars[match][
                    MatchResult.AWAY_FORFEIT if t1_is_home else MatchResult.HOME_FORFEIT
                ]
            else:
                score = completed.effective_score() if completed is not None else None
                if score is None:
                    h2h_game_won[(t1, t2)] = 0
                else:
                    h2h_game_won[(t1, t2)] = (
                        score.home_score if t1_is_home else score.away_score
                    )

        # Step 3: Ranking by total points. Teams whose possible points don't
        # overlap can never be tied: nothing more is modeled for them.
        points_range: dict[str, tuple[int, int]] = {}
        for t in team_ids:
            low = high = self._calculate_base_points(
                team_id=t, state=state, rules=rules
            )
            for match in state.remaining_matches:
                if t in (match.home, match.away):
                    points = [
                        self._points_for_team_in_match(
                            is_home=match.home == t, result=result, rules=rules
                        )
                        for result in MatchResult
                    ]
                    low += min(points)
                    high += max(points)
            points_range[t] = (low, high)

        tied: dict[tuple[str, str], cp_model.IntVar] = {}
        for t1, t2 in pairs:
            if points_range[t1][0] > points_range[t2][1]:
                model.add_bool_or([before[(t1, t2)]])
            elif points_range[t2][0] > points_range[t1][1]:
                model.add_bool_or([before[(t2, t1)]])
            else:
                more, same, less = _compared(
                    model, team_points[t1] - team_points[t2], f"pts_{t1}_{t2}"
                )
                model.add_implication(more, before[(t1, t2)])
                model.add_implication(less, before[(t2, t1)])
                tied[(t1, t2)] = tied[(t2, t1)] = same

        # A group of tied teams can't be larger than the number of teams able
        # to reach the same number of points.
        max_tied = (
            max(
                sum(1 for low, high in points_range.values() if low <= p <= high)
                for p in {low for low, _ in points_range.values()}
            )
            if points_range
            else 0
        )

        # Step 4: Tiebreak, following article 2.8 of the regulations (2025/26).
        #
        # Teams tied on points are ranked on the matches between them: by
        # points, then game point quotient. Whenever a criterion splits a
        # group, the procedure restarts for each group of teams still tied.
        #
        # This is modeled with levels, `tied` being the "still tied" relation
        # at a level (level 0: equal total points). Within a group of tied
        # teams at a level:
        # - More points from matches within the group rank higher.
        # - If these points split the group, the next level is "tied with the
        #   same points" (restart). Otherwise a better game point quotient
        #   within the group ranks higher, and the next level is "tied with the
        #   same quotient".
        # A level either splits a group or changes nothing, so one level less
        # than the largest possible group is enough. Teams still tied at the end
        # are in arbitrary order (drawing lots).
        #
        # Quotients won1/lost1 and won2/lost2 are compared by cross-products
        # (won1 * lost2 against won2 * lost1). A team without any game point
        # in its group has a quotient of 1, as in `ranking.py`: it counts as
        # 1 won and 1 lost.
        n_levels = max_tied - 1
        for level in range(n_levels):
            # Points from matches within each team's group.
            mini: dict[str, cp_model.LinearExprT] = {}
            # Game points won within each team's group, as terms: (other team,
            # BoolVar, game points counted if it is set).
            won_terms: dict[str, list[tuple[str, cp_model.IntVar, int]]] = {
                t: [] for t in team_ids
            }
            for t1 in team_ids:
                pts_terms: list[cp_model.LinearExprT] = []
                for t2 in team_ids:
                    gate = tied.get((t1, t2))
                    if gate is None or (t1, t2) not in match_between:
                        continue
                    name = f"L{level}_{t1}_{t2}"

                    h2h = h2h_points[(t1, t2)]
                    if isinstance(h2h, int):
                        pts_terms.append(gate * h2h)
                    else:
                        expr, upper_bound = h2h
                        gated_pts = model.new_int_var(0, upper_bound, f"pts_{name}")
                        model.add(gated_pts == expr).only_enforce_if(gate)
                        model.add(gated_pts == 0).only_enforce_if(~gate)
                        pts_terms.append(gated_pts)

                    game_won = h2h_game_won[(t1, t2)]
                    if isinstance(game_won, int):
                        if game_won:
                            won_terms[t1].append((t2, gate, game_won))
                    else:
                        won_terms[t1].append(
                            (
                                t2,
                                _all_of(model, [gate, game_won], f"won_{name}"),
                                FORFEIT_GAME_POINTS,
                            )
                        )
                mini[t1] = sum(pts_terms)

            # Game points won and lost within each team's group, both replaced
            # by 1 if they are both 0.
            won: dict[str, cp_model.IntVar] = {}
            lost: dict[str, cp_model.IntVar] = {}
            max_won: dict[str, int] = {}
            max_lost: dict[str, int] = {}
            for t in team_ids:
                if not any((t, t2) in tied for t2 in team_ids):
                    continue
                won_t = [(lit, coef) for _, lit, coef in won_terms[t]]
                lost_t = [
                    (lit, coef)
                    for t2 in team_ids
                    for other, lit, coef in won_terms[t2]
                    if other == t
                ]

                literals = [lit for lit, _ in won_t + lost_t]
                none = model.new_bool_var(f"no_game_points_L{level}_{t}")
                model.add_bool_and([~lit for lit in literals]).only_enforce_if(none)
                model.add_bool_or([*literals, none])

                max_won[t] = max(1, sum(coef for _, coef in won_t))
                won[t] = model.new_int_var(0, max_won[t], f"won_L{level}_{t}")
                model.add(won[t] == none + sum(lit * coef for lit, coef in won_t))
                max_lost[t] = max(1, sum(coef for _, coef in lost_t))
                lost[t] = model.new_int_var(0, max_lost[t], f"lost_L{level}_{t}")
                model.add(lost[t] == none + sum(lit * coef for lit, coef in lost_t))

            level_pairs = [pair for pair in pairs if pair in tied]

            # Whether points split each team's group.
            compared_mini = {}
            split_by: dict[str, list[cp_model.IntVar]] = {t: [] for t in team_ids}
            for t1, t2 in level_pairs:
                compared_mini[(t1, t2)] = _compared(
                    model, mini[t1] - mini[t2], f"mini_L{level}_{t1}_{t2}"
                )
                differ = _all_of(
                    model,
                    [tied[(t1, t2)], ~compared_mini[(t1, t2)][1]],
                    f"split_L{level}_{t1}_{t2}",
                )
                split_by[t1].append(differ)
                split_by[t2].append(differ)
            split: dict[str, cp_model.IntVar] = {}
            for t in team_ids:
                if split_by[t]:
                    split[t] = model.new_bool_var(f"split_L{level}_{t}")
                    model.add_max_equality(split[t], split_by[t])

            next_tied: dict[tuple[str, str], cp_model.IntVar] = {}
            for t1, t2 in level_pairs:
                is_tied = tied[(t1, t2)]
                more_mini, same_mini, less_mini = compared_mini[(t1, t2)]

                cross: dict[str, cp_model.IntVar] = {}
                for a, z in [(t1, t2), (t2, t1)]:
                    cross[a] = model.new_int_var(
                        0, max_won[a] * max_lost[z], f"cross_L{level}_{a}_{z}"
                    )
                    model.add_multiplication_equality(cross[a], [won[a], lost[z]])
                better_quotient, same_quotient, worse_quotient = _compared(
                    model, cross[t1] - cross[t2], f"q_L{level}_{t1}_{t2}"
                )

                for is_before, criterion in [
                    (before[(t1, t2)], [more_mini]),
                    (before[(t2, t1)], [less_mini]),
                    (before[(t1, t2)], [~split[t1], better_quotient]),
                    (before[(t2, t1)], [~split[t1], worse_quotient]),
                ]:
                    model.add_bool_or(
                        [~is_tied, *(~lit for lit in criterion), is_before]
                    )

                # Still tied: same points, and same quotient unless points split
                # the group (then the procedure restarts).
                if level < n_levels - 1:
                    b = model.new_bool_var(f"tied_L{level + 1}_{t1}_{t2}")
                    model.add_bool_and([is_tied, same_mini]).only_enforce_if(b)
                    model.add_bool_or([split[t1], same_quotient]).only_enforce_if(b)
                    model.add_bool_or([~is_tied, ~same_mini, ~split[t1], b])
                    model.add_bool_or([~is_tied, ~same_mini, ~same_quotient, b])
                    next_tied[(t1, t2)] = next_tied[(t2, t1)] = b
            tied = next_tied

        return team_positions

    def _apply_constraints(
        self,
        model: cp_model.CpModel,
        constraints: list[Constraint],
        match_vars: dict[Match, dict[MatchResult, cp_model.IntVar]],
        team_points: dict[str, cp_model.IntVar],
        team_positions: dict[str, cp_model.IntVar],
        state: ChampionshipState,
    ) -> None:
        """
        Apply user-specified constraints to the model.
        """

        for constraint in constraints:
            if isinstance(constraint, TeamPositionConstraint):
                pos = team_positions[constraint.team_id]
                if constraint.min_position:
                    model.add(pos >= constraint.min_position)
                if constraint.max_position:
                    model.add(pos <= constraint.max_position)

            elif isinstance(constraint, MatchResultConstraint):
                if constraint.match in match_vars:
                    model.add(match_vars[constraint.match][constraint.result] == 1)

            elif isinstance(constraint, TeamMinPointsConstraint):
                model.add(team_points[constraint.team_id] >= constraint.min_points)

            elif isinstance(constraint, NoForfeitConstraint):
                for outcomes in match_vars.values():
                    model.add(outcomes[MatchResult.HOME_FORFEIT] == 0)
                    model.add(outcomes[MatchResult.AWAY_FORFEIT] == 0)

            else:
                raise TypeError(f"Unknown constraint type: {type(constraint)}")

    def _add_hints(
        self,
        model: cp_model.CpModel,
        constraints: list[Constraint],
        match_vars: dict[Match, dict[MatchResult, cp_model.IntVar]],
        team_id: str | None,
        optimize_position: str | None,
    ) -> None:
        """
        Hint the search with the obvious scenario: teams looking for a high
        position win their matches, teams looking for a low one lose them, and
        other matches are draws.
        """

        # 1 for teams looking for a high position, -1 for a low one.
        goals: dict[str, int] = {}
        if team_id and optimize_position == "best":
            goals[team_id] = 1
        elif team_id and optimize_position == "worst":
            goals[team_id] = -1
        for constraint in constraints:
            if isinstance(constraint, TeamPositionConstraint):
                if constraint.max_position and not constraint.min_position:
                    goals.setdefault(constraint.team_id, 1)
                elif constraint.min_position and not constraint.max_position:
                    goals.setdefault(constraint.team_id, -1)

        if not goals:
            return

        for match, outcome_vars in match_vars.items():
            goal = goals.get(match.home, 0) - goals.get(match.away, 0)
            if goal > 0:
                hinted = MatchResult.HOME_WIN
            elif goal < 0:
                hinted = MatchResult.AWAY_WIN
            else:
                hinted = MatchResult.DRAW
            for result, var in outcome_vars.items():
                model.add_hint(var, result == hinted)

    def _extract_scenario(
        self,
        solver: cp_model.CpSolver,
        match_vars: dict[Match, dict[MatchResult, cp_model.IntVar]],
        team_points: dict[str, cp_model.IntVar],
        team_positions: dict[str, cp_model.IntVar],
        state: ChampionshipState,
    ) -> Scenario:
        """
        Extract a scenario from a solved model.
        """

        # Get match results
        results = {}
        for match, outcome_vars in match_vars.items():
            for result, var in outcome_vars.items():
                if solver.value(var) == 1:
                    results[match] = CompletedMatch(result=result)
                    break

        # Get standings
        standings = []
        for team in state.teams:
            standings.append(
                Standing(
                    team_id=team.id,
                    points=solver.value(team_points[team.id]),
                    position=solver.value(team_positions[team.id]),
                )
            )

        standings.sort(key=lambda s: s.position)
        return Scenario(match_results=results, standings=standings)

    def find_scenario(
        self,
        rules: Rules,
        state: ChampionshipState,
        team_id: str | None = None,
        optimize_position: str | None = None,
        constraints: list[Constraint] | None = None,
    ) -> Scenario | None:
        """
        Find a scenario matching the given constraints.

        Returns `None` if no scenario is possible.
        """

        model = cp_model.CpModel()
        constraints = constraints or []

        # Build the model
        match_vars, team_points = self._build_model(
            model=model, rules=rules, state=state
        )

        # Position variables for each team
        team_positions = self._add_position_variables(
            model=model,
            state=state,
            team_points=team_points,
            match_vars=match_vars,
            rules=rules,
        )

        # Apply user constraints
        self._apply_constraints(
            model=model,
            constraints=constraints,
            match_vars=match_vars,
            team_points=team_points,
            team_positions=team_positions,
            state=state,
        )

        # Optimization objective
        if team_id and optimize_position:
            if optimize_position == "best":
                # Minimize position (1 is best)
                model.minimize(team_positions[team_id])
            elif optimize_position == "worst":
                # Maximize position
                model.maximize(team_positions[team_id])

        self._add_hints(
            model=model,
            constraints=constraints,
            match_vars=match_vars,
            team_id=team_id,
            optimize_position=optimize_position,
        )

        # Solve
        solver = self._create_solver()
        status = solver.solve(model)

        if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return self._extract_scenario(
                solver=solver,
                match_vars=match_vars,
                team_points=team_points,
                team_positions=team_positions,
                state=state,
            )
        return None

    def find_all_scenarios(
        self,
        rules: Rules,
        state: ChampionshipState,
        constraints: list[Constraint] | None = None,
        limit: int | None = None,
    ) -> list[Scenario]:
        model = cp_model.CpModel()
        constraints = constraints or []

        match_vars, team_points = self._build_model(
            model=model, rules=rules, state=state
        )
        team_positions = self._add_position_variables(
            model=model,
            state=state,
            team_points=team_points,
            match_vars=match_vars,
            rules=rules,
        )
        self._apply_constraints(
            model=model,
            constraints=constraints,
            match_vars=match_vars,
            team_points=team_points,
            team_positions=team_positions,
            state=state,
        )

        solver = self._create_solver()
        collector = _SolutionCollector(
            match_vars=match_vars,
            team_points=team_points,
            team_positions=team_positions,
            state=state,
            limit=limit,
        )
        solver.parameters.enumerate_all_solutions = True
        solver.solve(model, collector)

        return collector.scenarios
