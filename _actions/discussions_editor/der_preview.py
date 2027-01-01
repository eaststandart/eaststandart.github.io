#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  der_preview.py
@about   Предварительный просмотр совпадений в GitHub Discussions.
@purpose Проверяет совпадения в GitHub Discussions без изменения содержимого.
@author  EastLab
@version 1.0.0
"""

import contextlib
import os
import re
import de_github_api
import der_preview_report
import requests
import sys
from datetime import datetime, timezone

GRAPHQL_URL = "https://api.github.com/graphql"
OWNER = "eaststandart"
REPOSITORY = "eaststandart.github.io"
TARGET_PHRASE = "*Проверил и отправил преподаватель: **EastLab***"
REPLACEMENT_PHRASE = "*Проверил и отправил преподаватель: **EastLab***"
REPORT_FILE = ".replacer-report.md"
REPORT_SEARCH_TEXT = ""
REQUEST_TIMEOUT = 30

class ReplacementError(Exception):
    """Raised when a replacement operation cannot be completed safely."""

def graphql_request(token, query, variables):
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
        "User-Agent": "GitHub-Discussion-Phrase-Replacer",
    }
    try:
        response = de_github_api.graphql_response(
            token, query, variables, "GitHub-Discussion-Phrase-Replacer"
        )
        response.raise_for_status()
    except requests.RequestException as error:
        raise ReplacementError(f"GitHub API request failed: {error}") from error

    try:
        payload = response.json()
    except ValueError as error:
        raise ReplacementError("GitHub API returned invalid JSON.") from error

    if not isinstance(payload, dict):
        raise ReplacementError("GitHub API returned an unexpected response.")
    if payload.get("errors"):
        details = "; ".join(
            item.get("message", str(item))
            for item in payload["errors"]
            if isinstance(item, dict)
        )
        raise ReplacementError(f"GitHub GraphQL error: {details}")
    return payload.get("data") or {}

def get_discussion(token, number):
    query = """
    query($owner: String!, $repo: String!, $number: Int!) {
      repository(owner: $owner, name: $repo) {
        discussion(number: $number) {
          id
          number
          title
          body
          url
        }
      }
    }
    """
    data = graphql_request(token, query, {
        "owner": OWNER, "repo": REPOSITORY, "number": number,
    })
    repository = data.get("repository") or {}
    discussion = repository.get("discussion")
    if not isinstance(discussion, dict):
        raise ReplacementError(
            f"Discussion #{number} was not found or is not accessible."
        )
    return discussion

def paginated_connection(token, query, variables, connection_path):
    cursor = None
    while True:
        current_variables = dict(variables)
        current_variables["after"] = cursor
        data = graphql_request(token, query, current_variables)
        value = data
        for key in connection_path:
            value = value.get(key) if isinstance(value, dict) else None
        connection = value or {}
        for node in connection.get("nodes") or []:
            if isinstance(node, dict):
                yield node
        page_info = connection.get("pageInfo") or {}
        if not page_info.get("hasNextPage"):
            break
        next_cursor = page_info.get("endCursor")
        if not next_cursor or next_cursor == cursor:
            raise ReplacementError("GitHub returned an invalid pagination cursor.")
        cursor = next_cursor

def list_comments(token, number):
    query = """
    query($owner: String!, $repo: String!, $number: Int!, $after: String) {
      repository(owner: $owner, name: $repo) {
        discussion(number: $number) {
          comments(first: 100, after: $after) {
            nodes { id databaseId body url }
            pageInfo { hasNextPage endCursor }
          }
        }
      }
    }
    """
    yield from paginated_connection(
        token, query,
        {"owner": OWNER, "repo": REPOSITORY, "number": number},
        ("repository", "discussion", "comments"),
    )

def list_replies(token, comment_node_id):
    query = """
    query($id: ID!, $after: String) {
      node(id: $id) {
        ... on DiscussionComment {
          replies(first: 100, after: $after) {
            nodes { id databaseId body url }
            pageInfo { hasNextPage endCursor }
          }
        }
      }
    }
    """
    yield from paginated_connection(
        token, query, {"id": comment_node_id}, ("node", "replies"),
    )

def collect_targets(token, discussion):
    targets = [{
        "kind": "Основное сообщение",
        "node_id": discussion["id"],
        "database_id": None,
        "url": discussion.get("url", ""),
        "discussion_url": discussion.get("url", ""),
        "body": discussion.get("body") or "",
    }]
    for comment in list_comments(token, discussion["number"]):
        targets.append({
            "kind": "Комментарий",
            "node_id": comment["id"],
            "database_id": comment.get("databaseId"),
            "url": comment.get("url", ""),
            "discussion_url": discussion.get("url", ""),
            "body": comment.get("body") or "",
        })
        for reply in list_replies(token, comment["id"]):
            targets.append({
                "kind": "Ответ",
                "node_id": reply["id"],
                "database_id": reply.get("databaseId"),
                "url": reply.get("url") or comment.get("url", ""),
                "discussion_url": discussion.get("url", ""),
                "body": reply.get("body") or "",
            })
    return targets

    mutation = """
    mutation($discussionId: ID!, $body: String!) {
      updateDiscussion(input: {discussionId: $discussionId, body: $body}) {
        discussion { id body }
      }
    }
    """
    data = graphql_request(token, mutation, {
        "discussionId": discussion_id, "body": body,
    })
    result = data.get("updateDiscussion") or {}
    if not isinstance(result.get("discussion"), dict):
        raise ReplacementError("GitHub did not confirm the discussion update.")

    mutation = """
    mutation($commentId: ID!, $body: String!) {
      updateDiscussionComment(input: {commentId: $commentId, body: $body}) {
        comment { id body }
      }
    }
    """
    data = graphql_request(token, mutation, {
        "commentId": comment_id, "body": body,
    })
    result = data.get("updateDiscussionComment") or {}
    if not isinstance(result.get("comment"), dict):
        raise ReplacementError("GitHub did not confirm the comment update.")

def list_discussions(token):
    query = """
    query($owner: String!, $repo: String!, $after: String) {
      repository(owner: $owner, name: $repo) {
        discussions(first: 100, after: $after, states: [OPEN, CLOSED]) {
          nodes { number title body url }
          pageInfo { hasNextPage endCursor }
        }
      }
    }
    """
    yield from paginated_connection(
        token, query, {"owner": OWNER, "repo": REPOSITORY},
        ("repository", "discussions"),
    )

def search_pattern(search_text, text_mode):
    if text_mode == "multiline":
        normalized = search_text.replace("\r\n", "\n").replace("\r", "\n")
        return re.compile(r"(?:\r\n|\n|\r)".join(
            re.escape(part) for part in normalized.split("\n")
        ))
    return re.compile(re.escape(search_text))

def count_matches(body, search_text, text_mode):
    return sum(1 for _ in search_pattern(search_text, text_mode).finditer(body))

def replace_matches(body, search_text, replacement_text, text_mode):
    pattern = search_pattern(search_text, text_mode)
    return pattern.subn(lambda _: replacement_text, body)

def report_code_lines(*args, **kwargs):
    return der_preview_report.report_code_lines(*args, **kwargs)

def write_all_preview_report(*args, **kwargs):
    return der_preview_report.write_all_preview_report(*args, **kwargs)

def write_all_apply_report(*args, **kwargs):
    return der_preview_report.write_all_apply_report(*args, **kwargs)

def excerpt_for(body, phrase, text_mode):
    match = search_pattern(phrase, text_mode).search(body)
    if match is None:
        return ""
    start = max(0, match.start() - 65)
    end = min(len(body), match.end() + 65)
    value = body[start:end].replace("\r", " ").replace("\n", " ")
    if start:
        value = "…" + value
    if end < len(body):
        value += "…"
    return value

def replacement_contexts(body, search_text, replacement_text, text_mode):
    match = search_pattern(search_text, text_mode).search(body)
    if match is None:
        return "", ""

    start = max(0, match.start() - 65)
    end = min(len(body), match.end() + 65)
    prefix = body[start:match.start()]
    suffix = body[match.end():end]

    before = body[start:end]
    after = prefix + replacement_text + suffix

    before = before.replace("\\r", " ").replace("\\n", " ")
    after = after.replace("\\r", " ").replace("\\n", " ")
    if start:
        before = "…" + before
        after = "…" + after
    if end < len(body):
        before += "…"
        after += "…"
    return before, after

def process_all(token, search_text, replacement_text, text_mode):
    results = []
    for discussion_stub in list_discussions(token):
        discussion = get_discussion(token, discussion_stub["number"])
        targets = collect_targets(token, discussion)
        results.append((discussion, targets))

    write_all_preview_report(results, search_text, replacement_text, text_mode)

    results = []
    replacements = 0
    for discussion_stub in list_discussions(token):
        discussion = get_discussion(token, discussion_stub["number"])
        targets = collect_targets(token, discussion)
        results.append((discussion, targets))
        if not apply:
            continue
        for item in targets:
            updated_body, count = replace_matches(
                item["body"], search_text, replacement_text, text_mode
            )
            if not count:
                continue
            if item["kind"] == "Основное сообщение":
                update_discussion(token, item["node_id"], updated_body)
            else:
                update_comment(token, item["node_id"], updated_body)
            replacements += count

    if not apply:
        write_all_preview_report(results, search_text, replacement_text, text_mode)
        return

    remaining = 0
    for discussion_stub in list_discussions(token):
        discussion = get_discussion(token, discussion_stub["number"])
        remaining += sum(
            count_matches(item["body"], search_text, text_mode)
            for item in collect_targets(token, discussion)
        )
    write_all_apply_report(
        results, search_text, replacement_text, replacements, remaining, text_mode
    )
    if remaining:
        raise ReplacementError(
            f"Mass replacement verification failed: {remaining} old occurrence(s) remain."
        )

def markdown_cell(*args, **kwargs):
    return der_preview_report.markdown_cell(*args, **kwargs)

def replacement_text_label(*args, **kwargs):
    return der_preview_report.replacement_text_label(*args, **kwargs)

def discussion_cell(*args, **kwargs):
    return der_preview_report.discussion_cell(*args, **kwargs)

def found_in_cell(*args, **kwargs):
    return der_preview_report.found_in_cell(*args, **kwargs)

def excerpt(*args, **kwargs):
    return der_preview_report.excerpt(*args, **kwargs)

def write_report(*args, **kwargs):
    return der_preview_report.write_report(*args, **kwargs)

def process(token, number, comment_id=None, text_mode="string"):
    discussion = get_discussion(token, number)
    targets = collect_targets(token, discussion)
    if comment_id is not None:
        targets = [item for item in targets if item["database_id"] == comment_id]
        if not targets:
            raise ReplacementError(
                f"Comment ID {comment_id} was not found in Discussion #{number}."
            )

    write_report(number, "preview", targets, text_mode=text_mode)

    discussion = get_discussion(token, number)
    targets = collect_targets(token, discussion)
    if comment_id is not None:
        targets = [item for item in targets if item["database_id"] == comment_id]
        if not targets:
            raise ReplacementError(
                f"Comment ID {comment_id} was not found in Discussion #{number}."
            )
    matched = [item for item in targets if count_matches(item["body"], TARGET_PHRASE, text_mode)]

    if not apply:
        write_report(number, "preview", targets, text_mode=text_mode)
        return

    replacements = 0
    for item in matched:
        updated_body, count = replace_matches(
            item["body"], TARGET_PHRASE, REPLACEMENT_PHRASE, text_mode
        )
        if item["kind"] == "Основное сообщение":
            update_discussion(token, item["node_id"], updated_body)
        else:
            update_comment(token, item["node_id"], updated_body)
        replacements += count

    refreshed_discussion = get_discussion(token, number)
    refreshed_targets = collect_targets(token, refreshed_discussion)
    if comment_id is not None:
        refreshed_targets = [
            item for item in refreshed_targets
            if item["database_id"] == comment_id
        ]
        if not refreshed_targets:
            raise ReplacementError(
                f"Comment ID {comment_id} was not found during verification in Discussion #{number}."
            )
    remaining = sum(
        count_matches(item["body"], TARGET_PHRASE, text_mode)
        for item in refreshed_targets
    )
    write_report(number, "apply", targets, replacements, remaining, text_mode)
    if remaining:
        raise ReplacementError(
            f"Replacement verification failed: {remaining} old phrase occurrence(s) remain."
        )

def _positive_integer(name, value):
    if isinstance(value, bool):
        raise ReplacementError(f"{name} must be a positive integer.")
    try:
        number = int(value)
    except (TypeError, ValueError) as error:
        raise ReplacementError(f"{name} must be a positive integer.") from error
    if number < 1 or str(value).strip() != str(number):
        raise ReplacementError(f"{name} must be a positive integer.")
    return number

def _run_operation(
    mode,
    token,
    search_text,
    replacement_text=None,
    text_mode="string",
    discussion_number=None,
    comment_id=None,
):
    """Выполняет Replacer и возвращает Markdown-отчёт без записи в _data."""
    global TARGET_PHRASE, REPLACEMENT_PHRASE, REPORT_FILE, REPORT_SEARCH_TEXT

    if mode != "preview":
        raise ReplacementError("Unsupported Replacer mode.")
    if not isinstance(token, str) or not token.strip():
        raise ReplacementError("GITHUB_TOKEN is not configured.")
    if not isinstance(search_text, str) or not search_text:
        raise ReplacementError("search_text must not be empty.")
    if replacement_text is None:
        replacement_text = ""
    if not isinstance(replacement_text, str):
        raise ReplacementError("replacement_text must be a string.")
    if text_mode not in ("string", "multiline"):
        raise ReplacementError("text_mode must be string or multiline.")

    if discussion_number is not None:
        discussion_number = _positive_integer(
            "discussion_number", discussion_number
        )
    if comment_id is not None:
        comment_id = _positive_integer("comment_id", comment_id)
        if discussion_number is None:
            raise ReplacementError(
                "discussion_number is required when comment_id is used."
            )

    REPORT_SEARCH_TEXT = search_text

    if text_mode == "multiline":
        search_text = (
            search_text.replace("\\r\\n", "\n")
            .replace("\\n", "\n")
            .replace("\\r", "\r")
        )
        replacement_text = (
            replacement_text.replace("\\r\\n", "\n")
            .replace("\\n", "\n")
            .replace("\\r", "\r")
        )

    TARGET_PHRASE = search_text
    REPLACEMENT_PHRASE = replacement_text
    REPORT_FILE = ".replacer-report.md"
    report_path = os.path.abspath(REPORT_FILE)

    try:
        with contextlib.redirect_stdout(sys.stderr):
            if discussion_number is None:
                process_all(token, TARGET_PHRASE, REPLACEMENT_PHRASE, text_mode=text_mode)
            else:
                process(token, discussion_number, comment_id=comment_id, text_mode=text_mode)

        with open(report_path, "r", encoding="utf-8") as report:
            content = report.read()
    finally:
        if os.path.exists(report_path):
            os.remove(report_path)

    return {
        "mode": mode,
        "filename": "replacer-report.md",
        "content": content,
        "metadata": {
            "discussion_number": discussion_number,
            "comment_id": comment_id,
        },
    }

def run_preview(
    token,
    search_text,
    replacement_text=None,
    text_mode="string",
    discussion_number=None,
    comment_id=None,
):
    """Выполняет только предварительный просмотр совпадений."""
    return _run_operation(
        mode="preview",
        token=token,
        search_text=search_text,
        replacement_text=replacement_text,
        text_mode=text_mode,
        discussion_number=discussion_number,
        comment_id=comment_id,
    )
