from inline_snapshot import snapshot

from .util import RULES_PATH, SMALL_LEAGUE_PATH, run_who_can_win


class TestWhoCanWin:
    def test_who_can_win(self):
        result = run_who_can_win(rules=RULES_PATH, state=SMALL_LEAGUE_PATH)

        assert result == snapshot(
            {
                "possible_winners": ["alpha", "gamma", "delta"],
                "example_scenarios": {
                    "alpha": {
                        "standings": [
                            {
                                "position": 1,
                                "team_id": "alpha",
                                "team_name": "Alpha TTC",
                                "points": 7,
                            },
                            {
                                "position": 2,
                                "team_id": "gamma",
                                "team_name": "Gamma Smash",
                                "points": 7,
                            },
                            {
                                "position": 3,
                                "team_id": "delta",
                                "team_name": "Delta Spin",
                                "points": 2,
                            },
                            {
                                "position": 4,
                                "team_id": "beta",
                                "team_name": "Beta Ping",
                                "points": 2,
                            },
                        ],
                        "match_results": [
                            {
                                "home": "alpha",
                                "away": "delta",
                                "result": "away_forfeit",
                            },
                            {"home": "beta", "away": "delta", "result": "home_forfeit"},
                            {
                                "home": "gamma",
                                "away": "delta",
                                "result": "away_forfeit",
                            },
                        ],
                    },
                    "gamma": {
                        "standings": [
                            {
                                "position": 1,
                                "team_id": "gamma",
                                "team_name": "Gamma Smash",
                                "points": 7,
                            },
                            {
                                "position": 2,
                                "team_id": "alpha",
                                "team_name": "Alpha TTC",
                                "points": 7,
                            },
                            {
                                "position": 3,
                                "team_id": "delta",
                                "team_name": "Delta Spin",
                                "points": 2,
                            },
                            {
                                "position": 4,
                                "team_id": "beta",
                                "team_name": "Beta Ping",
                                "points": 2,
                            },
                        ],
                        "match_results": [
                            {
                                "home": "alpha",
                                "away": "delta",
                                "result": "away_forfeit",
                            },
                            {"home": "beta", "away": "delta", "result": "home_forfeit"},
                            {
                                "home": "gamma",
                                "away": "delta",
                                "result": "away_forfeit",
                            },
                        ],
                    },
                    "delta": {
                        "standings": [
                            {
                                "position": 1,
                                "team_id": "delta",
                                "team_name": "Delta Spin",
                                "points": 6,
                            },
                            {
                                "position": 2,
                                "team_id": "alpha",
                                "team_name": "Alpha TTC",
                                "points": 6,
                            },
                            {
                                "position": 3,
                                "team_id": "gamma",
                                "team_name": "Gamma Smash",
                                "points": 6,
                            },
                            {
                                "position": 4,
                                "team_id": "beta",
                                "team_name": "Beta Ping",
                                "points": 4,
                            },
                        ],
                        "match_results": [
                            {
                                "home": "alpha",
                                "away": "delta",
                                "result": "away_win",
                            },
                            {"home": "beta", "away": "delta", "result": "away_forfeit"},
                            {
                                "home": "gamma",
                                "away": "delta",
                                "result": "away_win",
                            },
                        ],
                    },
                },
            }
        )
