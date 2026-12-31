#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  de_utility_dispatcher.py
@about   Общий управляющий скрипт Редактора дискуссий.
@purpose Определяет подсистему по группе и режиму запроса и передаёт параметры соответствующему управляющему модулю.
@author  EastLab
@version 1.0.0
"""

import argparse
import json
import os
import sys

from de_utility import UtilityError, run_utility


class DiscussionsEditorError(Exception):
    """Raised when a request cannot be routed or completed."""


MODE_GROUPS = {
    "preview": "replacer",
    "replace": "replacer",
    "build-map": "utility",
    "read-comment": ("utility", "replacer"),
    "format": "editor",
    "publish": "editor",
}


def run_request(group, mode, token, **parameters):
    """
    Route a request to its subsystem.

    The group and mode identify the operation. The keyword parameters carry
    the operation-specific values, such as discussion_number or comment_id.
    """
    expected_group = MODE_GROUPS.get(mode)
    if expected_group is None:
        raise DiscussionsEditorError(f"Unsupported mode: {mode}.")
    allowed_groups = expected_group if isinstance(expected_group, tuple) else (expected_group,)
    if group not in allowed_groups:
        raise DiscussionsEditorError(
            f"Mode {mode} does not belong to group {group}."
        )

    if group == "utility" or (group == "replacer" and mode == "read-comment"):
        try:
            return run_utility(mode, token, **parameters)
        except UtilityError as error:
            raise DiscussionsEditorError(str(error)) from error

    raise DiscussionsEditorError(
        f"The {group} subsystem is not implemented yet; "
        f"the request for mode {mode} was not executed."
    )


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
        description="Route a GitHub Discussions Editor request."
    )
    parser.add_argument(
        "--group",
        required=True,
        choices=("replacer", "utility", "editor"),
    )
    parser.add_argument(
        "--mode",
        required=True,
        choices=tuple(MODE_GROUPS),
    )
    parser.add_argument("--search-text")
    parser.add_argument(
        "--text-mode",
        choices=("string", "multiline"),
    )
    parser.add_argument("--discussion-number", type=positive_integer)
    parser.add_argument("--comment-id", type=positive_integer)
    return parser


def main(argv=None):
    args = build_argument_parser().parse_args(argv)
    token = os.environ.get("GITHUB_TOKEN", "")

    parameters = {
        "search_text": args.search_text,
        "text_mode": args.text_mode,
        "discussion_number": args.discussion_number,
        "comment_id": args.comment_id,
    }
    parameters = {
        key: value
        for key, value in parameters.items()
        if value is not None
    }

    try:
        result = run_request(
            args.group,
            args.mode,
            token,
            **parameters,
        )
    except DiscussionsEditorError as error:
        print(f"Discussions Editor error: {error}", file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
