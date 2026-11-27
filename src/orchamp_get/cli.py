import argparse
import json
import sys

import httpx2

from orchamp_get import cpsx
from orchamp_get.html_transform import strip_and_anonymize_html
from orchamp_get.parser import parse_html

FORMATS = ["classement", "cpsx"]


def cmd_fetch(url: str, *, anonymize: bool = False) -> int:
    """
    Fetch a standings page and output cleaned HTML.
    """

    try:
        response = httpx2.get(url)
        response.raise_for_status()
    except httpx2.HTTPError as e:
        print(f"Failed to fetch URL: {e}", file=sys.stderr)
        return 1

    html = strip_and_anonymize_html(html=response.text, anonymize=anonymize)
    print(html)
    return 0


def cmd_fetch_cpsx(url: str) -> int:
    """
    Fetch a league page from the "cpsx" website and output it unchanged.
    """

    request_url, fields = cpsx.request_for(url)

    try:
        if fields:
            response = httpx2.post(request_url, data=fields)
        else:
            response = httpx2.get(request_url)
        response.raise_for_status()
        cpsx.check_selection(cpsx.decode(response.content), fields)
    except (httpx2.HTTPError, cpsx.SelectionError) as e:
        print(f"Failed to fetch URL: {e}", file=sys.stderr)
        return 1

    # The page is output as received (not re-encoded), so that it remains
    # consistent with the encoding it declares.
    sys.stdout.buffer.write(response.content)
    return 0


def cmd_parse(file_path: str, *, format: str = "classement") -> int:
    """
    Parse a local HTML file and output championship state as JSON.
    """

    try:
        with open(file_path, "rb") as f:
            content = f.read()
    except OSError as e:
        print(json.dumps({"error": f"Failed to read file: {e}"}), file=sys.stderr)
        return 1

    if format == "cpsx":
        state = cpsx.parse_html(cpsx.decode(content))
    else:
        state = parse_html(content.decode("utf-8"))
    print(json.dumps(state, indent=2, ensure_ascii=False))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="orchamp-get",
        description="Fetch and parse league standings",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    fetch_parser = subparsers.add_parser(
        "fetch",
        help="Fetch a standings page and output cleaned HTML",
    )
    fetch_parser.add_argument("url", help="URL of the standings page")
    fetch_parser.add_argument(
        "--format",
        choices=FORMATS,
        default="classement",
        help="Website the page comes from (default: classement)",
    )
    fetch_parser.add_argument(
        "--anonymize",
        action="store_true",
        help="Anonymize team names and IDs (classement only)",
    )

    parse_parser = subparsers.add_parser(
        "parse",
        help="Parse a local HTML file and output JSON",
    )
    parse_parser.add_argument("file", help="Path to the HTML file")
    parse_parser.add_argument(
        "--format",
        choices=FORMATS,
        default="classement",
        help="Website the page comes from (default: classement)",
    )

    args = parser.parse_args()

    if args.command == "fetch":
        if args.format == "cpsx":
            if args.anonymize:
                parser.error("--anonymize is not supported with --format cpsx")
            return cmd_fetch_cpsx(args.url)
        return cmd_fetch(args.url, anonymize=args.anonymize)
    elif args.command == "parse":
        return cmd_parse(args.file, format=args.format)
    else:
        assert False, "Unreachable"


if __name__ == "__main__":
    sys.exit(main())
