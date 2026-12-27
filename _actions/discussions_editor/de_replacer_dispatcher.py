#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  de_replacer_dispatcher.py
@about   Управляющий скрипт подсистемы Replacer.
@purpose Проверяет параметры запроса и передаёт их обработчику предварительного просмотра или замены.
@author  EastLab
@version 1.0.0
"""

import argparse
import json
import os
import sys

from de_replacer import ReplacementError, run_replacer


def positive_integer(value):
    try:
        number = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(
            "must be a positive integer"
        ) from error
    if number < 1 or str(number) != value.strip():
        raise argparse.ArgumentTypeError(
            "must be a positive integer"
        )
    return number


def build_argument_parser():
    parser = argparse.ArgumentParser(
        description="Run a GitHub Discussions Replacer request."
    )
    parser.add_argument("--group", choices=("replacer",), required=True)
    parser.add_argument("--mode", choices=("preview", "replace"), required=True)
    parser.add_argument("--search-text", required=True)
    parser.add_argument("--replacement-text", required=True)
    parser.add_argument(
        "--text-mode",
        choices=("string", "multiline"),
        default="string",
    )
    parser.add_argument("--discussion-number", type=positive_integer)
    parser.add_argument("--comment-id", type=positive_integer)
    return parser


def main(argv=None):
    args = build_argument_parser().parse_args(argv)
    try:
        result = run_replacer(
            mode=args.mode,
            token=os.environ.get("GITHUB_TOKEN", ""),
            search_text=args.search_text,
            replacement_text=args.replacement_text,
            text_mode=args.text_mode,
            discussion_number=args.discussion_number,
            comment_id=args.comment_id,
        )
    except ReplacementError as error:
        print(f"Replacer error: {error}", file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
