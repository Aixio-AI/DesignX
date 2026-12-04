#!/usr/bin/env python3
"""Choose Chinese or English with an exact 50/50 random branch."""

from __future__ import annotations

import argparse
import json
import random
import secrets


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Choose one display language for an entire Chinese template."
    )
    parser.add_argument(
        "--seed",
        type=int,
        help="Optional deterministic seed for tests or reproducible pipelines.",
    )
    parser.add_argument("--json", action="store_true", help="Emit a JSON object.")
    args = parser.parse_args()

    bit = random.Random(args.seed).getrandbits(1) if args.seed is not None else secrets.randbits(1)
    language = "english" if bit else "chinese"
    if args.json:
        print(json.dumps({"language": language, "probability": 0.5}))
    else:
        print(language)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
