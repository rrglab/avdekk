"""Entry point of the portable offline Avdekk archive."""
import argparse
import json
from pathlib import Path
import sys
import zipfile

from telemetry_flow import Verdict
from telemetry_flow_cli import (
    SCHEMA, _unique_object, parse_document, report_document,
)

VERSION = "0.1.0"
FIXTURE = "fixtures/telemetry_undeclared_title.json"
MAX_INPUT_BYTES = 1024 * 1024


def demo_bytes():
    with zipfile.ZipFile(sys.argv[0]) as archive:
        return archive.read(FIXTURE)


def read_limited(stream):
    data = stream.read(MAX_INPUT_BYTES + 1)
    if len(data) > MAX_INPUT_BYTES:
        raise ValueError("input too large")
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="avdekk-telemetry.pyz",
        description="Offline comparison of preclassified telemetry metadata. "
                    "Does not capture network traffic or establish actual purpose.",
    )
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--demo", action="store_true",
                       help="run bundled synthetic demonstration")
    modes.add_argument("--example", action="store_true",
                       help="print the synthetic input JSON")
    modes.add_argument("--input", type=Path, metavar="FILE",
                       help="read a classified JSON file")
    modes.add_argument("--stdin", action="store_true",
                       help="read classified JSON from standard input")
    parser.add_argument("--version", action="version", version=VERSION)
    args = parser.parse_args(argv)
    if not (args.demo or args.example or args.input or args.stdin):
        parser.print_help()
        return 0
    try:
        if args.demo or args.example:
            data = demo_bytes()
            if args.example:
                sys.stdout.write(data.decode("utf-8"))
                return 0
            print("Synthetic demonstration; expected deviation (exit 1).", file=sys.stderr)
        elif args.stdin:
            data = read_limited(sys.stdin.buffer)
        else:
            with args.input.open("rb") as stream:
                data = read_limited(stream)
        report = parse_document(json.loads(data, object_pairs_hook=_unique_object))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, RecursionError):
        # Do not echo input paths, raw values or malformed JSON.
        print(json.dumps({"schema": SCHEMA, "verdict": "invalid_input"}))
        return 3
    print(json.dumps(report_document(report), indent=2, sort_keys=True))
    return {Verdict.MATCH_WITHIN_SCOPE: 0, Verdict.DEVIATION: 1,
            Verdict.INCONCLUSIVE: 2}[report.verdict]


if __name__ == "__main__":
    sys.exit(main())
