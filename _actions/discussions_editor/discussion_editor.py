#!/usr/bin/env python3
"""
@module  discussion_editor.py
@about   Модуль чтения и анализа GitHub Discussions.
@purpose Получает данные обсуждений, анализирует комментарии и формирует карту найденных упоминаний по заданным параметрам.
@author  EastLab
@version 1.0.0
"""
# -*- coding: utf-8 -*-
"""Read GitHub Discussions comments or build a map of a term's occurrences."""

import argparse
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

GRAPHQL_URL = "https://api.github.com/graphql"
OWNER = "eaststandart"
REPOSITORY = "eaststandart.github.io"
OUTPUT_DIR = Path("discussion-output")
OUTPUT_FILE = OUTPUT_DIR / "discussion-comment.md"
MAP_FILE = Path("_actions/discussions_editor/discussion-map.md")
REQUEST_TIMEOUT = 30


class DiscussionReadError(Exception):
    """Raised when GitHub Discussions data cannot be read."""


def graphql_request(token, query, variables):
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
        "User-Agent": "GitHub-Discussion-Reader",
    }
    try:
        response = requests.post(
            GRAPHQL_URL, json={"query": query, "variables": variables},
            headers=headers, timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
    except requests.RequestException as error:
        raise DiscussionReadError(f"GitHub API request failed: {error}") from error
    try:
        payload = response.json()
    except ValueError as error:
        raise DiscussionReadError("GitHub API returned invalid JSON.") from error
    if not isinstance(payload, dict):
        raise DiscussionReadError("GitHub API returned an unexpected response.")
    if payload.get("errors"):
        details = "; ".join(
            item.get("message", str(item))
            for item in payload["errors"] if isinstance(item, dict)
        )
        raise DiscussionReadError(f"GitHub GraphQL error: {details}")
    return payload.get("data") or {}


def read_comment(token, discussion_number, comment_id):
    query = """
    query($owner: String!, $repo: String!, $number: Int!, $after: String) {
      repository(owner: $owner, name: $repo) {
        discussion(number: $number) {
          title
          number
          comments(first: 100, after: $after) {
            nodes { databaseId body url createdAt author { login } }
            pageInfo { hasNextPage endCursor }
          }
        }
      }
    }
    """
    cursor = None
    while True:
        data = graphql_request(token, query, {
            "owner": OWNER, "repo": REPOSITORY,
            "number": discussion_number, "after": cursor,
        })
        repository = data.get("repository")
        discussion = repository.get("discussion") if isinstance(repository, dict) else None
        if not isinstance(discussion, dict):
            raise DiscussionReadError(
                f"Discussion #{discussion_number} was not found or is not accessible."
            )
        connection = discussion.get("comments") or {}
        for comment in connection.get("nodes") or []:
            if isinstance(comment, dict) and comment.get("databaseId") == comment_id:
                return discussion.get("title"), discussion, comment
        page_info = connection.get("pageInfo") or {}
        if not page_info.get("hasNextPage"):
            break
        next_cursor = page_info.get("endCursor")
        if not next_cursor or next_cursor == cursor:
            raise DiscussionReadError("GitHub returned an invalid pagination cursor.")
        cursor = next_cursor
    raise DiscussionReadError(
        f"Comment ID {comment_id} was not found in Discussion #{discussion_number}."
    )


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
            raise DiscussionReadError("GitHub returned an invalid pagination cursor.")
        cursor = next_cursor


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


def list_discussion_comments(token, discussion_number):
    query = """
    query($owner: String!, $repo: String!, $number: Int!, $after: String) {
      repository(owner: $owner, name: $repo) {
        discussion(number: $number) {
          comments(first: 100, after: $after) {
            nodes {
              id
              databaseId
              body
              url
            }
            pageInfo { hasNextPage endCursor }
          }
        }
      }
    }
    """
    yield from paginated_connection(
        token, query,
        {"owner": OWNER, "repo": REPOSITORY, "number": discussion_number},
        ("repository", "discussion", "comments"),
    )


def list_comment_replies(token, comment_node_id):
    query = """
    query($id: ID!, $after: String) {
      node(id: $id) {
        ... on DiscussionComment {
          replies(first: 100, after: $after) {
            nodes { databaseId body url }
            pageInfo { hasNextPage endCursor }
          }
        }
      }
    }
    """
    yield from paginated_connection(
        token, query, {"id": comment_node_id}, ("node", "replies"),
    )


def markdown_cell(value):
    return str(value or "").replace("|", r"\|").replace("\r", " ").replace("\n", " ").strip()


def matching_rows(text, discussion, object_type, comment_id, url, search_text, text_mode):
    if not isinstance(text, str) or not text:
        return []
    if text_mode == "multiline":
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        search_text = search_text.replace("\r\n", "\n").replace("\r", "\n")
    pattern = re.compile(re.escape(search_text), re.IGNORECASE)
    rows = []
    for match in pattern.finditer(text):
        start = max(0, match.start() - 70)
        end = min(len(text), match.end() + 70)
        excerpt = text[start:end].replace("\r", " ").replace("\n", " ")
        if start:
            excerpt = "…" + excerpt
        if end < len(text):
            excerpt += "…"
        rows.append(
            "| {number} | {kind} | {comment_id} | {matched} | {excerpt} | [Открыть]({url}) |".format(
                number=discussion["number"],
                kind=markdown_cell(object_type),
                comment_id=comment_id if comment_id is not None else "—",
                matched=markdown_cell(match.group(0)),
                excerpt=markdown_cell(excerpt),
                url=url or discussion.get("url", ""),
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
    data = graphql_request(token, query, {
        "owner": OWNER, "repo": REPOSITORY, "number": number,
    })
    repository = data.get("repository") or {}
    discussion = repository.get("discussion")
    if not isinstance(discussion, dict):
        raise DiscussionReadError(
            f"Discussion #{number} was not found or is not accessible."
        )
    return discussion


def build_occurrence_map(token, search_text, text_mode, discussion_number=None):
    rows = []
    discussion_count = 0
    comment_count = 0
    reply_count = 0

    discussions = (
        [get_discussion_for_map(token, discussion_number)]
        if discussion_number is not None
        else list_discussions(token)
    )
    for discussion in discussions:
        discussion_count += 1
        number = discussion["number"]
        rows.extend(matching_rows(
            discussion.get("title"), discussion, "Заголовок дискуссии",
            None, discussion.get("url"), search_text, text_mode,
        ))
        rows.extend(matching_rows(
            discussion.get("body"), discussion, "Основное сообщение",
            None, discussion.get("url"), search_text, text_mode,
        ))
        for comment in list_discussion_comments(token, number):
            comment_count += 1
            rows.extend(matching_rows(
                comment.get("body"), discussion, "Комментарий",
                comment.get("databaseId"), comment.get("url"), search_text, text_mode,
            ))
            if comment.get("id"):
                for reply in list_comment_replies(token, comment["id"]):
                    reply_count += 1
                    rows.extend(matching_rows(
                        reply.get("body"), discussion, "Ответ",
                        reply.get("databaseId"), reply.get("url") or comment.get("url"),
                        search_text, text_mode,
                    ))

    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    header = [
        "# Карта совпадений в GitHub Discussions",
        "",
        f"- Репозиторий: {OWNER}/{REPOSITORY}",
        f"- Область поиска: {'все открытые и закрытые дискуссии' if discussion_number is None else f'дискуссия #{discussion_number}'}",
        f"- Формат поиска: {text_mode}",
        f"- Поисковый текст: {markdown_cell(search_text)} (без учёта регистра; учитываются и вхождения внутри других слов)",
        f"- Сформировано: {generated_at}",
        f"- Проверено дискуссий: {discussion_count}",
        f"- Проверено комментариев: {comment_count}",
        f"- Проверено ответов: {reply_count}",
        f"- Найдено вхождений: {len(rows)}",
        "",
        "Для заголовка дискуссии и основного сообщения ID комментария не применяется.",
        "",
        "| Дискуссия № | Где найдено | ID комментария | Совпадение | Фрагмент текста | Ссылка |",
        "|---:|---|---:|---|---|---|",
    ]
    content = "\n".join(header + (rows or [
        "| — | Совпадений не найдено | — | — | — | — |"
    ])) + "\n"
    MAP_FILE.parent.mkdir(parents=True, exist_ok=True)
    MAP_FILE.write_text(content, encoding="utf-8")
    print(f"Discussions checked: {discussion_count}")
    print(f"Comments checked: {comment_count}")
    print(f"Replies checked: {reply_count}")
    print(f"Occurrences found: {len(rows)}")
    print(f"Markdown map saved to: {MAP_FILE}")


def read_one_comment(token, discussion_number, comment_id):
    title, discussion, comment = read_comment(token, discussion_number, comment_id)
    body = comment.get("body")
    if not isinstance(body, str):
        raise DiscussionReadError("GitHub did not return the comment Markdown body.")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(body, encoding="utf-8")
    author = (comment.get("author") or {}).get("login") or "unknown"
    print(f"Discussion: #{discussion['number']} — {title}")
    print(f"Comment ID: {comment['databaseId']}")
    print(f"Author: {author}")
    print(f"Created: {comment.get('createdAt', 'unknown')}")
    print(f"URL: {comment.get('url', '')}")
    print(f"Markdown saved to: {OUTPUT_FILE}")


def main():
    parser = argparse.ArgumentParser(
        description="Read one GitHub Discussions comment or build a term occurrence map."
    )
    parser.add_argument(
        "--mode", choices=("read-comment", "build-map"),
        default="read-comment",
    )
    parser.add_argument("--text-mode", choices=("string", "multiline"), default="string")
    parser.add_argument("--search-text", default=os.environ.get("DISCUSSION_SEARCH_TEXT", ""))
    parser.add_argument("--discussion", type=int)
    parser.add_argument("--comment-id", type=int)
    args = parser.parse_args()

    if args.mode == "read-comment":
        if args.discussion is None or args.comment_id is None:
            parser.error("--discussion and --comment-id are required in read-comment mode.")
        if args.discussion < 1 or args.comment_id < 1:
            parser.error("Discussion number and comment ID must be positive integers.")
    else:
        if args.discussion is not None and args.discussion < 1:
            parser.error("--discussion must be a positive integer.")
        if args.comment_id is not None:
            parser.error("--comment-id is not used in build-map mode.")
        if not args.search_text:
            parser.error("--search-text must not be empty.")
        if args.text_mode == "multiline":
            args.search_text = (
                args.search_text.replace("\\r\\n", "\n")
                .replace("\\n", "\n")
                .replace("\\r", "\r")
            )

    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        raise DiscussionReadError("GITHUB_TOKEN is not configured.")
    if args.mode == "build-map":
        build_occurrence_map(token, args.search_text, args.text_mode, args.discussion)
    else:
        read_one_comment(token, args.discussion, args.comment_id)


if __name__ == "__main__":
    try:
        main()
    except DiscussionReadError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
