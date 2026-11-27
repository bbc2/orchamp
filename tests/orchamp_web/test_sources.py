"""
Tests for data sources.
"""

from pathlib import Path

import httpx2
import pytest

from orchamp.models import ChampionshipState, Rules
from orchamp.ranking import compute_rankings
from orchamp_get.cpsx import SelectionError
from orchamp_web.config import DEFAULT_RULES, SourceType
from orchamp_web.sources import (
    ClassementDataSource,
    CpsxDataSource,
    JsonDataSource,
    get_data_source,
)

TESTS_DIR = Path(__file__).parent.parent


def _make_client(
    content: bytes, content_type: str = "application/octet-stream"
) -> httpx2.AsyncClient:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            200, content=content, headers={"content-type": content_type}
        )

    return httpx2.AsyncClient(transport=httpx2.MockTransport(handler))


class TestJsonDataSource:
    @pytest.mark.asyncio
    async def test_fetch_and_parse_fixture(self) -> None:
        """End-to-end test: JSON fixture → state dict → rankings."""

        fixture_path = TESTS_DIR / "orchamp" / "cli" / "data" / "small_league.json"
        content = fixture_path.read_bytes()
        client = _make_client(content, content_type="application/json")

        source = JsonDataSource()
        state_dict = await source.fetch_state(
            url="http://example.com/data.json",
            http_client=client,
        )

        # Verify we can parse the state
        state = ChampionshipState.from_dict(state_dict)
        assert len(state.teams) == 4
        assert len(state.completed_matches) == 3
        assert len(state.remaining_matches) == 3

        # Verify we can compute rankings
        rules = Rules.from_dict(DEFAULT_RULES)
        rankings = compute_rankings(state, rules)
        assert len(rankings) == 4

        # Alpha has 5 points (win=3 + draw=2), should be first
        alpha = next(r for r in rankings if r.team_id == "alpha")
        assert alpha.points == 5
        assert alpha.position == 1


class TestClassementDataSource:
    @pytest.mark.asyncio
    async def test_fetch_and_parse_fixture(self) -> None:
        """End-to-end test: HTML fixture → state dict → rankings."""

        fixture_path = TESTS_DIR / "orchamp_get" / "data" / "standings.html"
        content = fixture_path.read_bytes()
        client = _make_client(content, content_type="text/html")

        source = ClassementDataSource()
        state_dict = await source.fetch_state(
            url="http://example.com/page",
            http_client=client,
        )

        # Verify we can parse the state
        state = ChampionshipState.from_dict(state_dict)
        assert len(state.teams) == 7
        assert len(state.completed_matches) == 15
        assert len(state.remaining_matches) == 6

        # Verify we can compute rankings
        rules = Rules.from_dict(DEFAULT_RULES)
        rankings = compute_rankings(state, rules)
        assert len(rankings) == 7

        # Team A has 14 points, should be first
        team_a = next(r for r in rankings if r.team_id == "team_a")
        assert team_a.points == 14
        assert team_a.position == 1


class TestCpsxDataSource:
    @staticmethod
    def _make_recording_client(
        requests: list[httpx2.Request],
    ) -> httpx2.AsyncClient:
        fixture_path = TESTS_DIR / "orchamp_get" / "data" / "cpsx.html"
        content = fixture_path.read_bytes()

        def handler(request: httpx2.Request) -> httpx2.Response:
            requests.append(request)
            return httpx2.Response(
                200, content=content, headers={"content-type": "text/html"}
            )

        return httpx2.AsyncClient(transport=httpx2.MockTransport(handler))

    @pytest.mark.asyncio
    async def test_fetch_and_parse_fixture(self) -> None:
        """End-to-end test: HTML fixture → state dict → rankings."""

        requests: list[httpx2.Request] = []
        client = self._make_recording_client(requests)

        source = CpsxDataSource()
        state_dict = await source.fetch_state(
            url="http://example.com/index.php?saison=2026&division=_D3&phase=1",
            http_client=client,
        )

        # The league is selected by posting the form fields
        assert [(r.method, str(r.url)) for r in requests] == [
            ("POST", "http://example.com/index.php")
        ]
        assert requests[0].content == b"saison=2026&division=_D3&phase=1"

        # Verify we can parse the state
        state = ChampionshipState.from_dict(state_dict)
        assert len(state.teams) == 7
        assert len(state.completed_matches) == 9
        assert len(state.remaining_matches) == 12

        # Verify we can compute rankings
        rules = Rules.from_dict(DEFAULT_RULES)
        rankings = compute_rankings(state, rules)
        assert len(rankings) == 7

        # Club A (4) has 9 points (three wins), should be first, as on the page
        club_a_4 = next(r for r in rankings if r.team_id == "club_a_4")
        assert club_a_4.points == 9
        assert club_a_4.position == 1

    @pytest.mark.asyncio
    async def test_url_without_form_fields_is_a_plain_page(self) -> None:
        requests: list[httpx2.Request] = []
        client = self._make_recording_client(requests)

        source = CpsxDataSource()
        state_dict = await source.fetch_state(
            url="http://example.com/cpsx.html",
            http_client=client,
        )

        assert [(r.method, str(r.url)) for r in requests] == [
            ("GET", "http://example.com/cpsx.html")
        ]
        assert len(state_dict["teams"]) == 7

    @pytest.mark.asyncio
    async def test_page_for_another_league_is_rejected(self) -> None:
        """The website falls back to phase 1 when phase 2 doesn't exist."""

        client = self._make_recording_client([])

        source = CpsxDataSource()
        with pytest.raises(SelectionError):
            await source.fetch_state(
                url="http://example.com/index.php?saison=2026&division=_D3&phase=2",
                http_client=client,
            )


class TestGetDataSource:
    def test_get_classement_source(self) -> None:
        source = get_data_source(SourceType.CLASSEMENT)

        assert isinstance(source, ClassementDataSource)

    def test_get_cpsx_source(self) -> None:
        source = get_data_source(SourceType.CPSX)

        assert isinstance(source, CpsxDataSource)

    def test_get_json_source(self) -> None:
        source = get_data_source(SourceType.JSON)

        assert isinstance(source, JsonDataSource)
