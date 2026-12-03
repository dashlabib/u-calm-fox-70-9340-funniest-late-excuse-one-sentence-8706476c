#!/usr/bin/env python3
"""Publish the one-sentence late excuse for the make.fun bounty
"Funniest Late Excuse: One Sentence, Judged".

The excuse lives in ``entry.txt`` beside this file: the neighbour's
parrot has learned the alarm tone, cancelled it in a flawless
impression of its owner's voice, and then slept in while its owner
did exactly the same. This program reads that file as raw bytes, checks the text
against the bounty gate (UTF-8 text, one line, 1 to 199 characters,
not only white space), and writes the exact same bytes to
``entry.txt`` in the output directory. Nothing is stripped, trimmed
or re-encoded, so the judge reads precisely the sentence that was
written.

Characters are counted as Unicode code points, the same way the
gate counts them. Standard library only, no network, no clock, no
randomness, so two runs always produce identical output.

The output directory is ``--output-dir`` when given, else
``$MAKEFUN_OUTPUT_DIR`` when set, else ``/output``.

``--check`` validates ``entry.txt`` against the gate and exits
without writing anything, so a bad entry can be caught before a
run. ``--self-test`` publishes twice into throwaway directories
and compares the bytes, proving the output is deterministic.

Exit codes: 0 success, 1 the entry fails the gate or the output
cannot be written, 2 a command-line argument is unusable.
"""

import argparse
import os
import sys
import tempfile
from pathlib import Path

MAX_CHARS = 199
MIN_CHARS = 1


class EntryError(Exception):
    """The entry file fails the bounty gate."""


def entry_path() -> Path:
    return Path(__file__).resolve().parent / "entry.txt"


def load_entry_bytes() -> bytes:
    try:
        return entry_path().read_bytes()
    except FileNotFoundError as exc:
        raise EntryError("entry.txt not found next to main.py") from exc
    except OSError as exc:
        raise EntryError(f"cannot read entry.txt: {exc}") from exc


def validate_entry(data: bytes) -> str:
    """Decode ``data`` and validate it against the bounty gate.

    Every problem is reported at once, instead of stopping at the
    first one, so one run shows the whole repair list.
    """
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise EntryError(f"entry.txt is not valid UTF-8: {exc}") from exc
    problems = []
    if not text or text.isspace():
        problems.append("entry is empty or only white space")
    if "\n" in text or "\r" in text:
        problems.append("entry must be a single line")
    if len(text) < MIN_CHARS:
        problems.append(
            f"entry is {len(text)} characters, "
            f"below the {MIN_CHARS} minimum"
        )
    if len(text) > MAX_CHARS:
        problems.append(
            f"entry is {len(text)} characters, "
            f"over the {MAX_CHARS} limit"
        )
    if problems:
        raise EntryError("; ".join(problems))
    return text


def resolve_output_dir(cli_dir: str | None) -> Path:
    if cli_dir:
        return Path(cli_dir)
    env_dir = os.environ.get("MAKEFUN_OUTPUT_DIR")
    if env_dir:
        return Path(env_dir)
    return Path("/output")


def publish(data: bytes, out_dir: Path) -> Path:
    """Write ``data`` verbatim to ``entry.txt`` in ``out_dir``.

    The write is atomic: the bytes go to a scratch file in the
    same directory and are renamed into place, so a crash mid-write
    can never leave a half-written entry behind for the judge.
    """
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise EntryError(f"cannot create output directory: {exc}") from exc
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
        raise EntryError(f"cannot write entry.txt: {exc}") from exc
    if published != data:
        raise EntryError("published entry.txt differs from entry.txt")
    return target


def self_test() -> int:
    """Publish twice into throwaway directories and compare.

    The program claims two runs always produce identical output;
    this mode proves it rather than trusting the claim, and it
    runs the same load, validate and atomic-publish path the
    real run uses, so a regression in any of them fails here.
    Nothing is left behind: both temporary directories are removed.
    """
    try:
        data = load_entry_bytes()
        text = validate_entry(data)
    except EntryError as exc:
        print(f"self-test failed: {exc}", file=sys.stderr)
        return 1
    runs = []
    try:
        for _ in range(2):
            with tempfile.TemporaryDirectory() as tmp:
                target = publish(data, Path(tmp))
                runs.append(target.read_bytes())
    except EntryError as exc:
        print(f"self-test failed: {exc}", file=sys.stderr)
        return 1
    if runs[0] != runs[1]:
        print("self-test failed: two runs produced different bytes",
              file=sys.stderr)
        return 1
    if runs[0] != data:
        print("self-test failed: published bytes differ from entry.txt",
              file=sys.stderr)
        return 1
    print(
        f"self-test passed: two runs agree, {len(text)} characters, "
        f"{len(data)} bytes, 0 newlines"
    )
    return 0


def parse_args(argv=None):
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
    args = parse_args(argv)
    if args.check and args.self_test:
        print("error: --check and --self-test cannot be combined",
              file=sys.stderr)
        return 2
    if args.self_test:
        return self_test()
    try:
        data = load_entry_bytes()
        text = validate_entry(data)
        if args.check:
            print(
                f"entry.txt is valid: {len(text)} characters, "
                f"{len(data)} bytes, {len(text.split())} words, "
                "1 line, no trailing newline"
            )
            return 0
        target = publish(data, resolve_output_dir(args.output_dir))
    except EntryError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(
        f"published {len(text)} characters, {len(data)} bytes, "
        f"{len(text.split())} words to {target}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
