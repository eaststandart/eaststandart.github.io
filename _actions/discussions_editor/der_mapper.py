#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  der_mapper.py
@about   Построение карты совпадений в GitHub Discussions.
@purpose Проверяет запрос Replacer и строит карту вхождений текста в Discussions.
@author  EastLab
@version 1.0.0
"""

import argparse
import json
import os
import re
import der_mapper_report
import der_mapper_data
import sys
from datetime import datetime, timezone



class ReplacerMapError(Exception):
    """Raised when a Replacer request is invalid or cannot be completed."""


def _validate_parameters(mode, parameters):
    if mode == "mapper":
        allowed = {"search_text", "text_mode", "discussion_number"}
        required = {"search_text"}
    else:
        raise ReplacerMapError(
            "Unsupported Replacer mode. Expected mapper."
        )

    unknown = set(parameters) - allowed
    missing = required - {
        key for key, value in parameters.items() if value is not None
    }

    if unknown:
        names = ", ".join(sorted(unknown))
        raise ReplacerMapError(
            f"Parameters are not supported for {mode}: {names}."
        )
    if missing:
        names = ", ".join(sorted(missing))
        raise ReplacerMapError(
            f"Required parameters are missing for {mode}: {names}."
        )

    if mode == "mapper":
        text_mode = parameters.get("text_mode") or "string"
        if text_mode not in ("string", "multiline"):
            raise ReplacerMapError(
                "text_mode must be string or multiline."
            )
        discussion_number = parameters.get("discussion_number")
        if discussion_number is not None:
            discussion_number = _validate_positive_integer(
                "discussion_number", discussion_number
            )
        search_text = parameters.get("search_text")
        if not isinstance(search_text, str) or not search_text:
            raise ReplacerMapError("search_text must not be empty.")

        return {
            "search_text": search_text,
            "text_mode": text_mode,
            "discussion_number": discussion_number,
        }



def _validate_positive_integer(name, value):
    if isinstance(value, bool):
        raise ReplacerMapError(f"{name} must be a positive integer.")
    try:
        converted = int(value)
    except (TypeError, ValueError) as error:
        raise ReplacerMapError(
            f"{name} must be a positive integer."
        ) from error
    if str(value).strip() != str(converted) or converted < 1:
        raise ReplacerMapError(f"{name} must be a positive integer.")
    return converted


def run_mapper(mode, token, **parameters):
    """
    Run one Replacer operation.

    Returns a dictionary containing mode, filename, content and metadata.
    This function does not write files, create artifacts or dispatch workflows.
    """
    if not isinstance(token, str) or not token.strip():
        raise ReplacerMapError("GitHub token is not configured.")

    validated = _validate_parameters(mode, parameters)

    try:
        if mode == "mapper":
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

        raise ReplacerMapError("Unsupported Replacer mode.")

    except der_mapper_data.DiscussionMapError as error:
        raise ReplacerMapError(str(error)) from error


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
        description="Run a GitHub Discussions Replacer operation."
    )
    parser.add_argument(
        "--mode",
        required=True,
        choices=("mapper",),
    )
    parser.add_argument("--search-text")
    parser.add_argument(
        "--text-mode",
        choices=("string", "multiline"),
        default=None,
    )
    parser.add_argument("--discussion-number", type=positive_integer)
    return parser


def main(argv=None):
    parser = build_argument_parser()
    args = parser.parse_args(argv)
    token = os.environ.get("GITHUB_TOKEN", "")

    parameters = {
        "search_text": args.search_text,
        "text_mode": args.text_mode,
        "discussion_number": args.discussion_number,
    }
    parameters = {
        key: value
        for key, value in parameters.items()
        if value is not None
    }

    try:
        result = run_mapper(args.mode, token, **parameters)
    except ReplacerMapError as error:
        print(f"Replacer error: {error}", file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False))
    return 0


def markdown_cell(value):
    return (
        str(value or "")
        .replace("|", r"\|")
        .replace("\r", " ")
        .replace("\n", " ")
        .strip()
    )


def matching_rows(
    text,
    discussion,
    object_type,
    comment_id,
    url,
    search_text,
    text_mode,
):
    if not isinstance(text, str) or not text:
        return []

    if text_mode == "multiline":
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        search_text = (
            search_text.replace("\r\n", "\n").replace("\r", "\n")
        )

    pattern = re.compile(re.escape(search_text), re.IGNORECASE)
    rows = []
    for match in pattern.finditer(text):
        start = max(0, match.start() - 70)
        end = min(len(text), match.end() + 70)
        excerpt = text[start:end].replace("\\r", " ").replace("\\n", " ")
        if start:
            excerpt = "…" + excerpt
        if end < len(text):
            excerpt += "…"

        discussion_link = "[{number}]({discussion_url})".format(
            number=discussion["number"],
            discussion_url=discussion.get("url", ""),
        )
        if comment_id is not None:
            discussion_link += "-[{comment_id}]({comment_url})".format(
                comment_id=comment_id,
                comment_url=url or "",
            )
        rows.append(
            "| {discussion} | {kind} | {excerpt} |".format(
                discussion=discussion_link,
                kind=markdown_cell(object_type),
                excerpt=markdown_cell(excerpt),
            )
        )
    return rows


def get_discussion_for_map(token, number):
    query = """
    query($owner: String!, $repo: String!, $number: Int!) {
      repository(owner: $owner, name: $repo) {
        discussion(number: $number) {
          number
          title
          body
          url
        }
      }
    }
    """
    data = graphql_request(
        token,
        query,
        {"owner": OWNER, "repo": REPOSITORY, "number": number},
    )
    repository = data.get("repository")
    discussion = (
        repository.get("discussion")
        if isinstance(repository, dict)
        else None
    )
    if not isinstance(discussion, dict):
        raise DiscussionMapError(
            f"Discussion #{number} was not found or is not accessible."
        )
    return discussion


def _normalize_multiline_search(search_text):
    return (
        search_text.replace("\\r\\n", "\n")
        .replace("\\n", "\n")
        .replace("\\r", "\r")
    )


def build_occurrence_map(
    token,
    search_text,
    text_mode="string",
    discussion_number=None,
):
    if not isinstance(token, str) or not token.strip():
        raise DiscussionMapError("GitHub token is not configured.")
    if not isinstance(search_text, str) or not search_text:
        raise DiscussionMapError("search_text must not be empty.")
    if text_mode not in ("string", "multiline"):
        raise DiscussionMapError("text_mode must be string or multiline.")
    if discussion_number is not None and (
        isinstance(discussion_number, bool)
        or not isinstance(discussion_number, int)
        or discussion_number < 1
    ):
        raise DiscussionMapError(
            "discussion_number must be a positive integer."
        )
    if text_mode == "multiline":
        search_text = _normalize_multiline_search(search_text)

    rows = []
    discussion_count = 0
    comment_count = 0
    reply_count = 0

    discussions = (
        [der_mapper_data.get_discussion_for_map(token, discussion_number)]
        if discussion_number is not None
        else der_mapper_data.list_discussions(token)
    )

    for discussion in discussions:
        discussion_count += 1
        number = discussion["number"]

        rows.extend(
            matching_rows(
                discussion.get("title"),
                discussion,
                "Заголовок дискуссии",
                None,
                discussion.get("url"),
                search_text,
                text_mode,
            )
        )
        rows.extend(
            matching_rows(
                discussion.get("body"),
                discussion,
                "Основное сообщение",
                None,
                discussion.get("url"),
                search_text,
                text_mode,
            )
        )

        for comment in der_mapper_data.list_discussion_comments(token, number):
            comment_count += 1
            rows.extend(
                matching_rows(
                    comment.get("body"),
                    discussion,
                    "Комментарий",
                    comment.get("databaseId"),
                    comment.get("url"),
                    search_text,
                    text_mode,
                )
            )

            if comment.get("id"):
                for reply in der_mapper_data.list_comment_replies(token, comment["id"]):
                    reply_count += 1
                    rows.extend(
                        matching_rows(
                            reply.get("body"),
                            discussion,
                            "Ответ",
                            reply.get("databaseId"),
                            reply.get("url") or comment.get("url"),
                            search_text,
                            text_mode,
                        )
                    )

    return der_mapper_report.build_report(
        rows,
        discussion_count,
        comment_count,
        reply_count,
        search_text,
        text_mode,
        discussion_number,
    )


if __name__ == "__main__":
    raise SystemExit(main())
