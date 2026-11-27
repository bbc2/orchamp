from .util import CPSX_PATH, STANDINGS_PATH, run_cli_raw, run_parse


class TestParse:
    def test_parse_d3_ph1_2025_26(self) -> None:
        result = run_parse(STANDINGS_PATH)

        assert len(result["teams"]) == 7
        assert len(result["completed_matches"]) == 15
        assert len(result["remaining_matches"]) == 6

    def test_parse_cpsx(self) -> None:
        result = run_parse(CPSX_PATH, "--format", "cpsx")

        assert len(result["teams"]) == 7
        assert len(result["completed_matches"]) == 9
        assert len(result["remaining_matches"]) == 12
        assert result["rounds"][3]["date"] == "2026-12-03"

    def test_parse_unknown_format(self) -> None:
        result = run_cli_raw("parse", CPSX_PATH, "--format", "unknown")

        assert result.returncode != 0
        assert "invalid choice" in result.stderr

    def test_parse_nonexistent_file(self) -> None:
        result = run_cli_raw("parse", "/nonexistent/file.html")

        assert result.returncode != 0
        assert "error" in result.stderr


class TestFetch:
    def test_anonymize_is_not_supported_for_cpsx(self) -> None:
        result = run_cli_raw(
            "fetch", "http://example.invalid/", "--format", "cpsx", "--anonymize"
        )

        assert result.returncode != 0
        assert "--anonymize is not supported" in result.stderr


class TestInvalidSubcommand:
    def test_nonexistent_subcommand(self) -> None:
        result = run_cli_raw("nonexistent")

        assert result.returncode != 0
        assert "invalid choice" in result.stderr
