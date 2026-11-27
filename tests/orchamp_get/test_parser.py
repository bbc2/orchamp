from inline_snapshot import snapshot

from orchamp_get.parser import parse_html

from .util import STANDINGS_PATH


class TestParseHtml:
    def test_parse_d3_ph1_2025_26_teams(self) -> None:
        with open(STANDINGS_PATH, encoding="utf-8") as f:
            html = f.read()

        result = parse_html(html)

        assert result["teams"] == snapshot(
            [
                {"id": "team_a", "name": "Team A"},
                {"id": "team_b", "name": "Team B"},
                {"id": "team_c", "name": "Team C"},
                {"id": "team_d", "name": "Team D"},
                {"id": "team_e", "name": "Team E"},
                {"id": "team_f", "name": "Team F"},
                {"id": "team_g", "name": "Team G"},
            ]
        )

    def test_parse_d3_ph1_2025_26_completed_matches(self) -> None:
        with open(STANDINGS_PATH, encoding="utf-8") as f:
            html = f.read()

        result = parse_html(html)

        assert result["completed_matches"] == snapshot(
            [
                {
                    "home": "team_f",
                    "away": "team_d",
                    "home_score": 16,
                    "away_score": 14,
                    "result": "home_win",
                },
                {
                    "home": "team_c",
                    "away": "team_e",
                    "home_score": 11,
                    "away_score": 16,
                    "result": "away_win",
                },
                {
                    "home": "team_a",
                    "away": "team_g",
                    "home_score": 19,
                    "away_score": 11,
                    "result": "home_win",
                },
                {
                    "home": "team_e",
                    "away": "team_b",
                    "home_score": 11,
                    "away_score": 19,
                    "result": "away_win",
                },
                {
                    "home": "team_g",
                    "away": "team_c",
                    "home_score": 14,
                    "away_score": 16,
                    "result": "away_win",
                },
                {
                    "home": "team_d",
                    "away": "team_a",
                    "home_score": 11,
                    "away_score": 19,
                    "result": "away_win",
                },
                {
                    "home": "team_f",
                    "away": "team_e",
                    "home_score": 11,
                    "away_score": 19,
                    "result": "away_win",
                },
                {
                    "home": "team_b",
                    "away": "team_g",
                    "home_score": 20,
                    "away_score": 10,
                    "result": "home_win",
                },
                {
                    "home": "team_c",
                    "away": "team_a",
                    "home_score": 13,
                    "away_score": 17,
                    "result": "away_win",
                },
                {
                    "home": "team_g",
                    "away": "team_f",
                    "home_score": 19,
                    "away_score": 11,
                    "result": "home_win",
                },
                {
                    "home": "team_a",
                    "away": "team_b",
                    "home_score": 15,
                    "away_score": 15,
                    "result": "draw",
                },
                {
                    "home": "team_c",
                    "away": "team_d",
                    "home_score": 11,
                    "away_score": 19,
                    "result": "away_win",
                },
                {
                    "home": "team_f",
                    "away": "team_a",
                    "home_score": 14,
                    "away_score": 16,
                    "result": "away_win",
                },
                {
                    "home": "team_b",
                    "away": "team_c",
                    "home_score": 15,
                    "away_score": 15,
                    "result": "draw",
                },
                {
                    "home": "team_d",
                    "away": "team_e",
                    "home_score": 17,
                    "away_score": 13,
                    "result": "home_win",
                },
            ]
        )

    def test_parse_d3_ph1_2025_26_remaining_matches(self) -> None:
        with open(STANDINGS_PATH, encoding="utf-8") as f:
            html = f.read()

        result = parse_html(html)

        assert result["remaining_matches"] == snapshot(
            [
                {"home": "team_c", "away": "team_f"},
                {"home": "team_b", "away": "team_d"},
                {"home": "team_g", "away": "team_e"},
                {"home": "team_f", "away": "team_b"},
                {"home": "team_e", "away": "team_a"},
                {"home": "team_d", "away": "team_g"},
            ]
        )


def _page(*rows: str) -> str:
    """
    Minimal standings page with the given match rows (cells after the round).
    """

    teams = "".join(
        f"<tr><td class='club {t}'><label for='{t}'>{t.upper()}</label></td></tr>"
        for t in ("team_a", "team_b")
    )
    matches = "".join(f"<tr>{row}</tr>" for row in rows)
    return (
        f"<table class='champ tablesorter'><tbody>{teams}</tbody></table>"
        "<table class='champ'><tbody>"
        "<tr><th class='jours'>J01</th></tr>"
        f"{matches}"
        "</tbody></table>"
    )


def _row(home_score: str, away_score: str, home_points: str, away_points: str) -> str:
    return (
        "<td class='club team_a'><label for='team_a'>TEAM_A</label></td>"
        f"<td>{home_score}</td><td>{away_score}</td>"
        "<td class='club team_b'><label for='team_b'>TEAM_B</label></td>"
        f"<td>{home_points}</td><td>{away_points}</td>"
        "<td class='link noprint'><a href='sheet.html'>Feuille</a></td>"
    )


class TestParseResult:
    """
    Results come from the official league points in each row, not just scores.
    """

    def _parse(self, row: str) -> tuple[list[dict], list[dict]]:
        result = parse_html(_page(row))
        return result["completed_matches"], result["remaining_matches"]

    def test_normal_win(self) -> None:
        completed, remaining = self._parse(_row("18", "12", "3", "1"))

        assert [m["result"] for m in completed] == ["home_win"]
        assert remaining == []

    def test_forfeit_without_label(self) -> None:
        # A loser with 0 points forfeited, even when nothing says so.
        completed, _ = self._parse(_row("0", "20", "0", "3"))

        assert completed == [
            {
                "home": "team_a",
                "away": "team_b",
                "home_score": 0,
                "away_score": 20,
                "result": "home_forfeit",
            }
        ]

    def test_remaining_match(self) -> None:
        completed, remaining = self._parse(_row("", "", "", ""))

        assert completed == []
        assert remaining == [{"home": "team_a", "away": "team_b"}]

    def test_rows_that_are_not_counted_matches_are_dropped(self) -> None:
        # Unplayed (0-0 points), penalty entry (negative points), and match
        # with no points, e.g. against a team that withdrew.
        for row in [
            _row("0", "0", "0", "0"),
            _row("0", "0", "-1", "-1"),
            _row("20", "0", "", ""),
        ]:
            assert self._parse(row) == ([], [])
