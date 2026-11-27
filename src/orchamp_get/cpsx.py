"""
Extractor for league pages from the "cpsx" website.

This is an alternative to the "classement" extractor (`orchamp_get.parser`).
The website covers more seasons, but only at the team level: a league page
has the standings and, for each round, its date and the score of each match.

A league page is obtained by submitting a form, so a league is identified
here by a URL whose query string holds the form fields, e.g.
`http://host/index.php?saison=2026&division=_D3&phase=1`. The page is
requested with `request_for()` and checked with `check_selection()`.

Limitations:

- Teams have no ID on the page, so IDs are derived from their names.
- The points awarded for a match are not on the page, so forfeits are
  inferred from the scores.
- Results are the ones obtained at the table: scores that the league
  corrected afterwards (e.g. for an ineligible player) are not reflected.
"""

import re
import unicodedata
from typing import Any
from urllib.parse import parse_qsl, urlsplit, urlunsplit

from bs4 import BeautifulSoup, Tag

from orchamp_get.parser import ParsedMatch, ParsedRound, ParsedTeam, state_dict

# The pages declare this encoding in a `<meta>` tag, not in the HTTP headers.
ENCODING = "iso-8859-1"

_TEAM_NAME_RE = re.compile(r"^(?P<club>.*?)\s*\((?P<number>\d+)\)$")

# E.g. "Journée 3 du 19 Novembre 2026".
_ROUND_RE = re.compile(
    r"^journee\s+(?P<number>\d+)\s+du\s+(?P<day>\d{1,2})\s+(?P<month>[a-z]+)"
    r"\s+(?P<year>\d{4})$"
)

_MONTHS = {
    name: number
    for number, name in enumerate(
        [
            "janvier",
            "fevrier",
            "mars",
            "avril",
            "mai",
            "juin",
            "juillet",
            "aout",
            "septembre",
            "octobre",
            "novembre",
            "decembre",
        ],
        start=1,
    )
}


class SelectionError(ValueError):
    """
    The page is not the one that was requested.
    """


def request_for(url: str) -> tuple[str, dict[str, str]]:
    """
    Split a league URL into the URL to request and the form fields to post.

    A URL without a query string has no form fields: it is a plain page to
    get (e.g. a saved copy).
    """

    parts = urlsplit(url)
    fields = dict(parse_qsl(parts.query, keep_blank_values=True))
    return urlunsplit(parts._replace(query="")), fields


def decode(content: bytes) -> str:
    """
    Decode the raw content of a page.
    """

    return content.decode(ENCODING)


def check_selection(html: str, fields: dict[str, str]) -> None:
    """
    Check that a page is the one requested with the given form fields.

    The website doesn't report unknown leagues: it silently falls back to
    another one (e.g. to phase 1 when phase 2 has not started yet).
    """

    soup = BeautifulSoup(html, "html.parser")

    for name, expected in fields.items():
        select = soup.find("select", attrs={"name": name})
        option = select.find("option", selected=True) if select else None
        actual = str(option.get("value")) if option else None
        if actual != expected:
            raise SelectionError(
                f"Requested {name}={expected!r} but the page is for {name}={actual!r}"
            )


def _text(tag: Tag) -> str:
    return tag.get_text().replace("\xa0", " ").strip()


def _fold(text: str) -> str:
    """
    Lowercase a text and strip its accents.
    """

    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", _fold(text)).strip("_")


def _team(raw_name: str) -> ParsedTeam:
    """
    Build a team from its name on the page, e.g. "Alpha Club(2)".

    The name is normalized to the form used by the "classement" website
    ("Alpha Club (2)"), and the ID is derived from it ("alpha_club_2").
    """

    match = _TEAM_NAME_RE.match(raw_name)
    if match is None:
        return ParsedTeam(id=_slug(raw_name), name=raw_name)

    club, number = match["club"], int(match["number"])
    return ParsedTeam(id=f"{_slug(club)}_{number}", name=f"{club} ({number})")


def _parse_round_title(title: str) -> tuple[str, str | None]:
    """
    Parse the title of a round into its name (e.g. "J03") and ISO date.

    A title in an unknown format is kept as the name, without a date.
    """

    match = _ROUND_RE.match(" ".join(_fold(title).split()))
    if match is None or match["month"] not in _MONTHS:
        return title, None

    month, day = _MONTHS[match["month"]], int(match["day"])
    return (
        f"J{int(match['number']):02d}",
        f"{match['year']}-{month:02d}-{day:02d}",
    )


def _parse_score(cell: Tag | None) -> int | None:
    if cell is None:
        return None
    try:
        return int(_text(cell))
    except ValueError:
        return None


def _result(home_score: int, away_score: int) -> str | None:
    """
    Result of a match from its score, or None if it doesn't count as a match.

    A played match gives each team at least one point per individual match,
    so a team only gets 0 by forfeiting (the other team is then given 20, or
    10 in older seasons). A 0-0 can't be told apart from a match that was
    not played, and awards no points in either case.
    """

    if home_score == 0 and away_score == 0:
        return None
    if home_score == 0:
        return "home_forfeit"
    if away_score == 0:
        return "away_forfeit"
    if home_score > away_score:
        return "home_win"
    if home_score < away_score:
        return "away_win"
    return "draw"


def parse_teams(soup: BeautifulSoup) -> list[ParsedTeam]:
    """
    Parse teams from the standings table, in standings order.
    """

    teams: list[ParsedTeam] = []
    seen_ids: set[str] = set()

    standings = soup.find(id="tabClassement")
    if standings is None:
        return teams

    for cell in standings.find_all("td", class_="colEquipe"):
        raw_name = _text(cell)
        if not raw_name:
            continue
        team = _team(raw_name)
        if team.id not in seen_ids:
            teams.append(team)
            seen_ids.add(team.id)

    return teams


def parse_rounds(soup: BeautifulSoup) -> list[ParsedRound]:
    """
    Parse matches grouped by round.

    Matches are located by their cells rather than by their rows: the pages
    leave a row open after the title of each round, so the rows of a round
    end up nested in one another.
    """

    rounds: list[ParsedRound] = []

    for block in soup.find_all("div", class_="tabJournee"):
        title = block.find("th", class_="colJournee")
        if title is None:
            continue
        name, date = _parse_round_title(_text(title))

        matches: list[ParsedMatch] = []
        for home_cell in block.find_all("td", class_="colDom"):
            away_cell = home_cell.find_next_sibling("td", class_="colVis")
            if away_cell is None:
                continue

            home_name, away_name = _text(home_cell), _text(away_cell)
            if not home_name or not away_name:
                continue

            home_score = _parse_score(
                home_cell.find_next_sibling("td", class_="colPtsDom")
            )
            away_score = _parse_score(
                home_cell.find_next_sibling("td", class_="colPtsVis")
            )

            result = None
            if home_score is None or away_score is None:
                home_score = away_score = None
            else:
                result = _result(home_score, away_score)
                if result is None:
                    continue

            matches.append(
                ParsedMatch(
                    home=_team(home_name).id,
                    away=_team(away_name).id,
                    home_score=home_score,
                    away_score=away_score,
                    result=result,
                    round_name=name,
                    date=date,
                )
            )

        if matches:
            rounds.append(ParsedRound(name=name, date=date, matches=matches))

    return rounds


def parse_html(html: str) -> dict[str, Any]:
    """
    Parse HTML from a league page and return championship state as a dict.

    The returned dict has the same format as the one returned by the
    "classement" extractor.
    """

    soup = BeautifulSoup(html, "html.parser")

    return state_dict(teams=parse_teams(soup), rounds=parse_rounds(soup))
