import pytest
from inline_snapshot import snapshot

from orchamp_get import cpsx

from .util import CPSX_PATH


def _fixture_html() -> str:
    with open(CPSX_PATH, "rb") as f:
        return cpsx.decode(f.read())


def _round_html(title: str, rows: list[tuple[str, str, str, str]]) -> str:
    """
    Build a page with one round, the way the website does (including the
    row that it leaves open after the title).
    """

    matches = "".join(
        f"""
            <tr>
                <td class="colDom"><div>{home}&nbsp;</div></td>
                <td class="colPtsDom">{home_score}</td>
                <td class="colSep">&nbsp;-&nbsp;</td>
                <td class="colPtsVis">{away_score}</td>
                <td class="colVis"><div>&nbsp;{away}</div></td>
            </tr>"""
        for home, home_score, away_score, away in rows
    )
    return f"""
        <div class="tabJournee">
            <table>
                <tr>
                    <th class="colJournee" colspan="6">{title}</th>
                <tr>{matches}
            </table>
        </div>"""


class TestParseHtml:
    def test_teams(self) -> None:
        result = cpsx.parse_html(_fixture_html())

        assert result["teams"] == snapshot(
            [
                {"id": "club_a_4", "name": "CLUB A (4)"},
                {"id": "club_b_4", "name": "CLUB B (4)"},
                {"id": "club_c_3", "name": "CLUB C (3)"},
                {"id": "club_a_5", "name": "CLUB A (5)"},
                {"id": "club_d_4", "name": "CLUB D (4)"},
                {"id": "club_e_1", "name": "CLUB E (1)"},
                {"id": "club_c_4", "name": "CLUB C (4)"},
            ]
        )

    def test_completed_matches(self) -> None:
        result = cpsx.parse_html(_fixture_html())

        assert result["completed_matches"] == snapshot(
            [
                {
                    "home": "club_b_4",
                    "away": "club_c_4",
                    "home_score": 18,
                    "away_score": 12,
                    "result": "home_win",
                },
                {
                    "home": "club_a_5",
                    "away": "club_d_4",
                    "home_score": 14,
                    "away_score": 16,
                    "result": "away_win",
                },
                {
                    "home": "club_e_1",
                    "away": "club_a_4",
                    "home_score": 13,
                    "away_score": 17,
                    "result": "away_win",
                },
                {
                    "home": "club_c_4",
                    "away": "club_c_3",
                    "home_score": 12,
                    "away_score": 18,
                    "result": "away_win",
                },
                {
                    "home": "club_d_4",
                    "away": "club_b_4",
                    "home_score": 11,
                    "away_score": 19,
                    "result": "away_win",
                },
                {
                    "home": "club_a_4",
                    "away": "club_a_5",
                    "home_score": 18,
                    "away_score": 12,
                    "result": "home_win",
                },
                {
                    "home": "club_c_3",
                    "away": "club_d_4",
                    "home_score": 18,
                    "away_score": 12,
                    "result": "home_win",
                },
                {
                    "home": "club_b_4",
                    "away": "club_a_4",
                    "home_score": 11,
                    "away_score": 19,
                    "result": "away_win",
                },
                {
                    "home": "club_a_5",
                    "away": "club_e_1",
                    "home_score": 15,
                    "away_score": 12,
                    "result": "home_win",
                },
            ]
        )

    def test_remaining_matches(self) -> None:
        result = cpsx.parse_html(_fixture_html())

        assert result["remaining_matches"] == snapshot(
            [
                {"home": "club_a_4", "away": "club_c_3"},
                {"home": "club_e_1", "away": "club_b_4"},
                {"home": "club_d_4", "away": "club_c_4"},
                {"home": "club_c_3", "away": "club_e_1"},
                {"home": "club_b_4", "away": "club_a_5"},
                {"home": "club_c_4", "away": "club_a_4"},
                {"home": "club_a_5", "away": "club_c_3"},
                {"home": "club_e_1", "away": "club_c_4"},
                {"home": "club_a_4", "away": "club_d_4"},
                {"home": "club_c_3", "away": "club_b_4"},
                {"home": "club_c_4", "away": "club_a_5"},
                {"home": "club_d_4", "away": "club_e_1"},
            ]
        )

    def test_rounds(self) -> None:
        result = cpsx.parse_html(_fixture_html())

        assert [
            (r["name"], r["date"], len(r["matches"])) for r in result["rounds"]
        ] == snapshot(
            [
                ("J01", "2026-10-15", 3),
                ("J02", "2026-11-05", 3),
                ("J03", "2026-11-19", 3),
                ("J04", "2026-12-03", 3),
                ("J05", "2026-12-17", 3),
                ("J06", "2027-01-07", 3),
                ("J07", "2027-01-21", 3),
            ]
        )
        assert result["rounds"][2]["matches"][0] == snapshot(
            {
                "home": "club_c_3",
                "away": "club_d_4",
                "home_score": 18,
                "away_score": 12,
                "result": "home_win",
            }
        )
        assert result["rounds"][3]["matches"][0] == snapshot(
            {
                "home": "club_a_4",
                "away": "club_c_3",
                "home_score": None,
                "away_score": None,
            }
        )

    def test_empty_page(self) -> None:
        result = cpsx.parse_html("<html><body></body></html>")

        assert result == snapshot(
            {
                "teams": [],
                "completed_matches": [],
                "remaining_matches": [],
                "rounds": [],
            }
        )


class TestResults:
    def _matches(self, rows: list[tuple[str, str, str, str]]) -> list[dict]:
        html = _round_html("Journée 1 du 07 Octobre 2021", rows)
        result = cpsx.parse_html(html)
        return result["completed_matches"]

    def test_draw(self) -> None:
        matches = self._matches([("ALPHA(1)", "15", "15", "BETA(1)")])

        assert [m["result"] for m in matches] == ["draw"]

    def test_away_forfeit(self) -> None:
        matches = self._matches([("ALPHA(1)", "20", "0", "BETA(1)")])

        assert matches == snapshot(
            [
                {
                    "home": "alpha_1",
                    "away": "beta_1",
                    "home_score": 20,
                    "away_score": 0,
                    "result": "away_forfeit",
                }
            ]
        )

    def test_home_forfeit(self) -> None:
        matches = self._matches([("ALPHA(1)", "0", "10", "BETA(1)")])

        assert [m["result"] for m in matches] == ["home_forfeit"]

    def test_scores_not_adding_up_to_thirty(self) -> None:
        """A team with a missing player still plays its match."""

        matches = self._matches([("ALPHA(1)", "9", "11", "BETA(1)")])

        assert [m["result"] for m in matches] == ["away_win"]

    def test_match_without_points_is_not_counted(self) -> None:
        html = _round_html(
            "Journée 1 du 07 Octobre 2021",
            [("ALPHA(1)", "0", "0", "BETA(1)"), ("GAMMA(1)", "16", "14", "DELTA(1)")],
        )

        result = cpsx.parse_html(html)

        assert result["remaining_matches"] == []
        assert [(m["home"], m["away"]) for m in result["completed_matches"]] == [
            ("gamma_1", "delta_1")
        ]

    def test_each_match_is_parsed_once(self) -> None:
        """The row left open after the title nests the rows of the round."""

        matches = self._matches(
            [
                ("ALPHA(1)", "16", "14", "BETA(1)"),
                ("GAMMA(1)", "12", "18", "DELTA(1)"),
                ("ALPHA(2)", "15", "15", "BETA(2)"),
            ]
        )

        assert [(m["home"], m["away"]) for m in matches] == [
            ("alpha_1", "beta_1"),
            ("gamma_1", "delta_1"),
            ("alpha_2", "beta_2"),
        ]


class TestRoundTitles:
    @pytest.mark.parametrize(
        ("title", "expected"),
        [
            ("Journée 1 du 07 Octobre 2021", ("J01", "2021-10-07")),
            ("Journée 5 du 09 Decembre 2021", ("J05", "2021-12-09")),
            ("Journée 12 du 4 Décembre 2025", ("J12", "2025-12-04")),
            ("Journée 14 du 12 Février 2026", ("J14", "2026-02-12")),
            ("Journée 9 du 20 Août 2026", ("J09", "2026-08-20")),
            ("1 er tour de octobre 2026", ("1 er tour de octobre 2026", None)),
            ("Journée 3 du 19 Brumaire 2026", ("Journée 3 du 19 Brumaire 2026", None)),
        ],
    )
    def test_name_and_date(self, title: str, expected: tuple[str, str | None]) -> None:
        html = _round_html(title, [("ALPHA(1)", "", "", "BETA(1)")])

        result = cpsx.parse_html(html)

        assert [(r["name"], r["date"]) for r in result["rounds"]] == [expected]


class TestTeams:
    @pytest.mark.parametrize(
        ("raw_name", "expected"),
        [
            ("ALPHA(1)", ("alpha_1", "ALPHA (1)")),
            ("ALPHA CLUB(12)", ("alpha_club_12", "ALPHA CLUB (12)")),
            ("Alpha Élan (2)", ("alpha_elan_2", "Alpha Élan (2)")),
            ("ALPHA", ("alpha", "ALPHA")),
        ],
    )
    def test_id_and_name(self, raw_name: str, expected: tuple[str, str]) -> None:
        html = f"""
            <div id="tabClassement"><table>
                <tr><th class="colEquipe">Equipe</th></tr>
                <tr><td class="colEquipe">&nbsp;{raw_name}</td></tr>
            </table></div>"""

        result = cpsx.parse_html(html)

        assert [(t["id"], t["name"]) for t in result["teams"]] == [expected]


class TestRequestFor:
    def test_query_string_becomes_form_fields(self) -> None:
        result = cpsx.request_for(
            "http://example.com/index.php?saison=2026&division=_D3&phase=1"
        )

        assert result == (
            "http://example.com/index.php",
            {"saison": "2026", "division": "_D3", "phase": "1"},
        )

    def test_url_without_query_string(self) -> None:
        result = cpsx.request_for("http://example.com/page.html")

        assert result == ("http://example.com/page.html", {})


class TestCheckSelection:
    def test_matching_selection(self) -> None:
        cpsx.check_selection(
            _fixture_html(), {"saison": "2026", "division": "_D3", "phase": "1"}
        )

    def test_no_fields(self) -> None:
        cpsx.check_selection("<html></html>", {})

    def test_fallback_to_another_phase(self) -> None:
        with pytest.raises(cpsx.SelectionError, match="phase='2'.*phase='1'"):
            cpsx.check_selection(
                _fixture_html(), {"saison": "2026", "division": "_D3", "phase": "2"}
            )

    def test_unknown_field(self) -> None:
        with pytest.raises(cpsx.SelectionError, match="poule='A'.*poule=None"):
            cpsx.check_selection(_fixture_html(), {"poule": "A"})
