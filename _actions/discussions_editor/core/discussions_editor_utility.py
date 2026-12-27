#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  discussions_editor_utility.py
@about   Управляющий модуль подсистемы Utility.
@purpose Проверяет запрос Utility, вызывает специализированный обработчик и возвращает результат в машиночитаемом формате.
@author  EastLab
@version 1.0.0
"""

import argparse
import json
import os
import sys

from utility.comment_map_builder import (
    DiscussionMapError,
    build_occurrence_map,
)
from utility.comment_reader import (
    DiscussionCommentError,
    read_one_comment,
)


class UtilityError(Exception):
    """Raised when a Utility request is invalid or cannot be completed."""


def _validate_parameters(mode, parameters):
    if mode == "build-map":
        allowed = {"search_text", "text_mode", "discussion_number"}
        required = {"search_text"}
    elif mode == "read-comment":
        allowed = {"discussion_number", "comment_id"}
        required = {"discussion_number", "comment_id"}
    else:
        raise UtilityError(
            "Unsupported Utility mode. Expected build-map or read-comment."
        )

    unknown = set(parameters) - allowed
    missing = required - {
        key for key, value in parameters.items() if value is not None
    }

    if unknown:
        names = ", ".join(sorted(unknown))
        raise UtilityError(
            f"Parameters are not supported for {mode}: {names}."
        )
    if missing:
        names = ", ".join(sorted(missing))
        raise UtilityError(
            f"Required parameters are missing for {mode}: {names}."
        )

    if mode == "build-map":
        text_mode = parameters.get("text_mode") or "string"
        if text_mode not in ("string", "multiline"):
            raise UtilityError(
                "text_mode must be string or multiline."
            )
        discussion_number = parameters.get("discussion_number")
        if discussion_number is not None:
            discussion_number = _validate_positive_integer(
                "discussion_number", discussion_number
            )
        search_text = parameters.get("search_text")
        if not isinstance(search_text, str) or not search_text:
            raise UtilityError("search_text must not be empty.")

        return {
            "search_text": search_text,
            "text_mode": text_mode,
            "discussion_number": discussion_number,
        }

    discussion_number = _validate_positive_integer(
        "discussion_number", parameters.get("discussion_number")
    )
    comment_id = _validate_positive_integer(
        "comment_id", parameters.get("comment_id")
    )
    return {
        "discussion_number": discussion_number,
        "comment_id": comment_id,
    }


def _validate_positive_integer(name, value):
    if isinstance(value, bool):
        raise UtilityError(f"{name} must be a positive integer.")
    try:
        converted = int(value)
    except (TypeError, ValueError) as error:
        raise UtilityError(
            f"{name} must be a positive integer."
        ) from error
    if str(value).strip() != str(converted) or converted < 1:
        raise UtilityError(f"{name} must be a positive integer.")
    return converted


def run_utility(mode, token, **parameters):
    """
    Run one Utility operation.

    Returns a dictionary containing mode, filename, content and metadata.
    This function does not write files, create artifacts or dispatch workflows.
    """
    if not isinstance(token, str) or not token.strip():
        raise UtilityError("GitHub token is not configured.")

    validated = _validate_parameters(mode, parameters)

    try:
        if mode == "build-map":
            content, stats = build_occurrence_map(
                token=token,
                search_text=validated["search_text"],
                text_mode=validated["text_mode"],
                discussion_number=validated["discussion_number"],
            )
            return {
                "mode": mode,
                "filename": "discussion-map.md",
                "content": content,
                "metadata": stats,
            }

        content, metadata = read_one_comment(
            token=token,
            discussion_number=validated["discussion_number"],
            comment_id=validated["comment_id"],
        )
        return {
            "mode": mode,
            "filename": "discussion-comment.md",
            "content": content,
            "metadata": metadata,
        }

    except (DiscussionMapError, DiscussionCommentError) as error:
        raise UtilityError(str(error)) from error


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
        description="Run a GitHub Discussions Utility operation."
    )
    parser.add_argument(
        "--mode",
        required=True,
        choices=("build-map", "read-comment"),
    )
    parser.add_argument("--search-text")
    parser.add_argument(
        "--text-mode",
        choices=("string", "multiline"),
        default=None,
    )
    parser.add_argument("--discussion-number", type=positive_integer)
    parser.add_argument("--comment-id", type=positive_integer)
    return parser


def main(argv=None):
    parser = build_argument_parser()
    args = parser.parse_args(argv)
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
        result = run_utility(args.mode, token, **parameters)
    except UtilityError as error:
        print(f"Utility error: {error}", file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
