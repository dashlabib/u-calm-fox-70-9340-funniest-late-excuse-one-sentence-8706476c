#!/usr/bin/env python3
"""Hand the judge the one-sentence late excuse for the make.fun bounty
"Funniest Late Excuse: One Sentence, Judged".

The excuse itself is kept in ``entry.txt`` next to this file: a
neighbour's parrot picked up the alarm tone, switched the alarm off
by doing a spot-on impression of its owner's voice, and then had a
lie-in while its owner did the very same thing. This script reads
that file as raw bytes, runs it past the bounty gate (UTF-8 text,
a single line, between 1 and 199 characters, more than just blank
space), and copies those exact bytes into ``entry.txt`` inside the
output directory. Nothing is stripped, trimmed or re-encoded, so
the judge sees precisely the sentence that was written down.

Length is measured in Unicode code points, matching how the gate
counts. Only the standard library is used; there is no network,
no clock and no randomness, so repeated runs always agree.

The output directory comes from ``--output-dir`` when given, else
``$MAKEFUN_OUTPUT_DIR`` when set, else ``/output``.

``--check`` only validates ``entry.txt`` against the gate and then
stops without writing anything, so a bad entry is caught before a
real run. ``--self-test`` publishes twice into throwaway folders
and compares the bytes, showing the output is deterministic.

Exit codes: 0 success, 1 the entry fails the gate or the output
cannot be written, 2 a command-line argument is unusable.
"""

import argparse
import os
import sys
import tempfile
from pathlib import Path

CHAR_LIMIT = 199
CHAR_FLOOR = 1


class GateError(Exception):
    """The entry file fails the bounty gate."""


def entry_file() -> Path:
    return Path(__file__).resolve().parent / "entry.txt"


def read_entry_bytes() -> bytes:
    try:
        return entry_file().read_bytes()
    except FileNotFoundError as exc:
        raise GateError("entry.txt not found next to main.py") from exc
    except OSError as exc:
        raise GateError(f"cannot read entry.txt: {exc}") from exc


def _gate_problems(text: str) -> list:
    """Collect every gate violation in ``text`` at once.

    Reporting the full list in one go, rather than bailing out on
    the first fault, means a single run shows everything to fix.
    """
    problems = []
    if not text or text.isspace():
        problems.append("entry is empty or only white space")
    if "\n" in text or "\r" in text:
        problems.append("entry must be a single line")
    if len(text) < CHAR_FLOOR:
        problems.append(
            f"entry is {len(text)} characters, "
            f"below the {CHAR_FLOOR} minimum"
        )
    if len(text) > CHAR_LIMIT:
        problems.append(
            f"entry is {len(text)} characters, "
            f"over the {CHAR_LIMIT} limit"
        )
    return problems


def check_entry(data: bytes) -> str:
    """Decode ``data`` and run it past the bounty gate."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise GateError(f"entry.txt is not valid UTF-8: {exc}") from exc
    problems = _gate_problems(text)
    if problems:
        raise GateError("; ".join(problems))
    return text


def pick_output_dir(cli_dir: str | None) -> Path:
    if cli_dir:
        return Path(cli_dir)
    env_dir = os.environ.get("MAKEFUN_OUTPUT_DIR")
    if env_dir:
        return Path(env_dir)
    return Path("/output")


def publish_entry(data: bytes, out_dir: Path) -> Path:
    """Write ``data`` verbatim to ``entry.txt`` in ``out_dir``.

    The write is atomic: the bytes first land in a scratch file in
    the same directory and are then renamed into place, so a crash
    halfway through can never leave a half-written entry behind
    for the judge.
    """
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise GateError(f"cannot create output directory: {exc}") from exc
    target = out_dir / "entry.txt"
    staging = out_dir / ".entry.txt.tmp"
    try:
        staging.write_bytes(data)
        os.replace(staging, target)
        published = target.read_bytes()
    except OSError as exc:
        try:
            staging.unlink(missing_ok=True)
        except OSError:
            pass
        raise GateError(f"cannot write entry.txt: {exc}") from exc
    if published != data:
        raise GateError("published entry.txt differs from entry.txt")
    return target


def run_self_test() -> int:
    """Publish twice into throwaway folders and compare the bytes.

    Two runs are supposed to agree exactly; this mode checks that
    claim instead of taking it on trust. It goes through the same
    read, check and atomic-publish steps as a real run, so any
    regression in those steps fails here too. Both temporary
    folders are cleaned up afterwards, leaving nothing behind.
    """
    try:
        data = read_entry_bytes()
        text = check_entry(data)
    except GateError as exc:
        print(f"self-test failed: {exc}", file=sys.stderr)
        return 1
    published_runs = []
    try:
        for _round in range(2):
            with tempfile.TemporaryDirectory() as tmp:
                target = publish_entry(data, Path(tmp))
                published_runs.append(target.read_bytes())
    except GateError as exc:
        print(f"self-test failed: {exc}", file=sys.stderr)
        return 1
    if published_runs[0] != published_runs[1]:
        print("self-test failed: two runs produced different bytes",
              file=sys.stderr)
        return 1
    if published_runs[0] != data:
        print("self-test failed: published bytes differ from entry.txt",
              file=sys.stderr)
        return 1
    print(
        f"self-test passed: two runs agree, {len(text)} characters, "
        f"{len(data)} bytes, 0 newlines"
    )
    return 0


def build_parser(argv=None):
    """Build the command-line parser and parse ``argv``.

    ``argv`` defaults to the real command line when left out, and
    the parsed options are handed straight back to the caller.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        default=None,
        help="directory to write entry.txt into",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="validate entry.txt against the gate and exit, "
        "without publishing anything",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="publish twice into temporary directories and check "
        "the outputs are byte-identical",
    )
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = build_parser(argv)
    if args.check and args.self_test:
        print("error: --check and --self-test cannot be combined",
              file=sys.stderr)
        return 2
    if args.self_test:
        return run_self_test()
    try:
        data = read_entry_bytes()
        text = check_entry(data)
        if args.check:
            print(
                f"entry.txt is valid: {len(text)} characters, "
                f"{len(data)} bytes, {len(text.split())} words, "
                "1 line, no trailing newline"
            )
            return 0
        target = publish_entry(data, pick_output_dir(args.output_dir))
    except GateError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(
        f"published {len(text)} characters, {len(data)} bytes, "
        f"{len(text.split())} words to {target}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
