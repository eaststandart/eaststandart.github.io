#!/usr/bin/env python3
"""
@module  replace_phrase.py
@about   Модуль точечной замены фраз в GitHub Discussions.
@purpose Проверяет и применяет точечную замену указанной фразы в выбранном обсуждении, сохраняя возможность предварительного просмотра.
@author  EastLab
@version 1.0.0
"""
# -*- coding: utf-8 -*-
"""Preview and apply one exact phrase replacement in a GitHub Discussion."""

import argparse
import os
import sys
from datetime import datetime, timezone

import requests

GRAPHQL_URL = "https://api.github.com/graphql"
OWNER = "eaststandart"
REPOSITORY = "eaststandart.github.io"
TARGET_PHRASE = "*Проверил и отправил преподаватель: **EastLab***"
REPLACEMENT_PHRASE = "*Проверил и отправил преподаватель: **EastLab***"
REPORT_FILE = "discussion-output/replacement-report.md"
REQUEST_TIMEOUT = 30
TEST_DISCUSSION_NUMBER = 38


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
        response = requests.post(
            GRAPHQL_URL,
            json={"query": query, "variables": variables},
            headers=headers,
            timeout=REQUEST_TIMEOUT,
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
        "body": discussion.get("body") or "",
    }]
    for comment in list_comments(token, discussion["number"]):
        targets.append({
            "kind": "Комментарий",
            "node_id": comment["id"],
            "database_id": comment.get("databaseId"),
            "url": comment.get("url", ""),
            "body": comment.get("body") or "",
        })
        for reply in list_replies(token, comment["id"]):
            targets.append({
                "kind": "Ответ",
                "node_id": reply["id"],
                "database_id": reply.get("databaseId"),
                "url": reply.get("url") or comment.get("url", ""),
                "body": reply.get("body") or "",
            })
    return targets


def update_discussion(token, discussion_id, body):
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


def update_comment(token, comment_id, body):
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


def write_all_preview_report(results):
    lines = [
        "# Предварительный отчёт по точной фразе в GitHub Discussions",
        "",
        f"- Репозиторий: [{OWNER}/{REPOSITORY}](https://github.com/{OWNER}/{REPOSITORY})",
        "- Область проверки: все открытые и закрытые дискуссии" if include_test else "- Область проверки: все открытые и закрытые дискуссии, кроме тестовой № 38",
        f"- Старая фраза: {TARGET_PHRASE}",
        f"- Новая фраза (только для справки): {REPLACEMENT_PHRASE}",
        f"- Проверено дискуссий: {len(results)}",
        f"- Сформировано: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        "",
        "**Режим только для чтения. Замены не выполнялись. Заголовки дискуссий не проверялись.**",
        "",
    ]
    total_objects = 0
    total_occurrences = 0
    discussions_with_matches = 0
    for discussion, targets in results:
        matched = [item for item in targets if TARGET_PHRASE in item["body"]]
        occurrences = sum(item["body"].count(TARGET_PHRASE) for item in matched)
        total_objects += len(matched)
        total_occurrences += occurrences
        if matched:
            discussions_with_matches += 1
        lines.extend([
            f"## [#{discussion['number']}: {markdown_cell(discussion.get('title'))}]({discussion.get('url')})",
            f"- Объектов с совпадениями: {len(matched)}",
            f"- Точных совпадений: {occurrences}",
            "",
            "| Тип объекта | ID комментария | Совпадений | Фрагмент | Ссылка |",
            "|---|---:|---:|---|---|",
        ])
        if matched:
            for item in matched:
                lines.append(
                    "| {kind} | {comment_id} | {count} | {excerpt} | [Открыть]({url}) |".format(
                        kind=markdown_cell(item["kind"]),
                        comment_id=item["database_id"] if item["database_id"] is not None else "—",
                        count=item["body"].count(TARGET_PHRASE),
                        excerpt=markdown_cell(excerpt(item["body"])),
                        url=item["url"],
                    )
                )
        else:
            lines.append("| Совпадений не найдено | — | 0 | — | — |")
        lines.append("")
    lines[7:7] = [
        f"- Дискуссий с совпадениями: {discussions_with_matches}",
        f"- Всего объектов с совпадениями: {total_objects}",
        f"- Всего точных совпадений: {total_occurrences}",
    ]
    os.makedirs("discussion-output", exist_ok=True)
    with open(REPORT_FILE, "w", encoding="utf-8") as report:
        report.write("\n".join(lines) + "\n")
    print(
        f"Checked discussions: {len(results)}; "
        f"matching discussions: {discussions_with_matches}; "
        f"matching objects: {total_objects}; exact occurrences: {total_occurrences}"
    )


def preview_all(token, include_test=False):
    results = []
    for discussion_stub in list_discussions(token):
        number = discussion_stub["number"]
        if not include_test and number == TEST_DISCUSSION_NUMBER:
            continue
        discussion = get_discussion(token, number)
        targets = collect_targets(token, discussion)
        results.append((discussion, targets))
    write_all_preview_report(results)

def write_all_apply_report(results, replacements, remaining, include_test=False):
    lines = [
        "# Отчёт о массовой точечной замене в GitHub Discussions",
        "",
        f"- Репозиторий: [{OWNER}/{REPOSITORY}](https://github.com/{OWNER}/{REPOSITORY})",
        "- Область: все открытые и закрытые дискуссии" if include_test else "- Область: все открытые и закрытые дискуссии, кроме тестовой № 38",
        f"- Старая фраза: {TARGET_PHRASE}",
        f"- Новая фраза: {REPLACEMENT_PHRASE}",
        f"- Проверено дискуссий: {len(results)}",
        f"- Выполнено замен: {replacements}",
        f"- Осталось старых совпадений после повторной проверки: {remaining}",
        f"- Проверка: {'успешна' if remaining == 0 else 'НЕ ПРОЙДЕНА'}",
        f"- Сформировано: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        "",
        "Заменялась только точная фраза в основном сообщении, комментариях и ответах. Заголовки и другие варианты написания не изменялись.",
        "",
    ]
    for discussion, targets in results:
        changed = [item for item in targets if TARGET_PHRASE in item["body"]]
        if not changed:
            continue
        lines.extend([
            f"## [#{discussion['number']}: {markdown_cell(discussion.get('title'))}]({discussion.get('url')})",
            "| Тип объекта | ID комментария | Замен до операции | Ссылка |",
            "|---|---:|---:|---|",
        ])
        for item in changed:
            lines.append(
                "| {kind} | {comment_id} | {count} | [Открыть]({url}) |".format(
                    kind=markdown_cell(item["kind"]),
                    comment_id=item["database_id"] if item["database_id"] is not None else "—",
                    count=item["body"].count(TARGET_PHRASE),
                    url=item["url"],
                )
            )
        lines.append("")
    os.makedirs("discussion-output", exist_ok=True)
    with open(REPORT_FILE, "w", encoding="utf-8") as report:
        report.write("\\n".join(lines) + "\\n")
    print(
        f"Checked discussions: {len(results)}; replacements: {replacements}; "
        f"remaining old occurrences: {remaining}"
    )


def replace_all(token, include_test=False):
    results = []
    replacements = 0
    for discussion_stub in list_discussions(token):
        number = discussion_stub["number"]
        if not include_test and number == TEST_DISCUSSION_NUMBER:
            continue
        discussion = get_discussion(token, number)
        targets = collect_targets(token, discussion)
        results.append((discussion, targets))
        for item in targets:
            count = item["body"].count(TARGET_PHRASE)
            if not count:
                continue
            updated_body = item["body"].replace(TARGET_PHRASE, REPLACEMENT_PHRASE)
            if item["kind"] == "Основное сообщение":
                update_discussion(token, item["node_id"], updated_body)
            else:
                update_comment(token, item["node_id"], updated_body)
            replacements += count

    remaining = 0
    for discussion_stub in list_discussions(token):
        number = discussion_stub["number"]
        if not include_test and number == TEST_DISCUSSION_NUMBER:
            continue
        discussion = get_discussion(token, number)
        remaining += sum(
            item["body"].count(TARGET_PHRASE)
            for item in collect_targets(token, discussion)
        )

    write_all_apply_report(results, replacements, remaining, include_test=include_test)
    if remaining:
        raise ReplacementError(
            f"Mass replacement verification failed: {remaining} old phrase occurrence(s) remain."
        )


def markdown_cell(value):
    return str(value or "").replace("|", r"\|").replace("\r", " ").replace("\n", " ").strip()


def excerpt(body):
    position = body.find(TARGET_PHRASE)
    if position < 0:
        return ""
    start = max(0, position - 65)
    end = min(len(body), position + len(TARGET_PHRASE) + 65)
    value = body[start:end].replace("\r", " ").replace("\n", " ")
    if start:
        value = "…" + value
    if end < len(body):
        value += "…"
    return value


def write_report(number, mode, targets, replacements=0, remaining=None):
    matched = [item for item in targets if TARGET_PHRASE in item["body"]]
    total_matches = sum(item["body"].count(TARGET_PHRASE) for item in matched)
    lines = [
        "# Отчёт о точечной замене в GitHub Discussions",
        "",
        f"- Дискуссия: [#{number}](https://github.com/{OWNER}/{REPOSITORY}/discussions/{number})",
        f"- Режим: {mode}",
        f"- Сформировано: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        f"- Искомая фраза: {TARGET_PHRASE}",
        f"- Новая фраза: {REPLACEMENT_PHRASE}",
        f"- Объектов с совпадениями: {len(matched)}",
        f"- Совпадений до операции: {total_matches}",
    ]
    if mode == "preview":
        lines.append("- Изменения не выполнялись.")
    else:
        lines.extend([
            f"- Выполнено замен: {replacements}",
            f"- Осталось старых совпадений после повторной проверки: {remaining}",
            f"- Проверка: {'успешна' if remaining == 0 else 'НЕ ПРОЙДЕНА'}",
        ])
    lines.extend([
        "",
        "Заголовок дискуссии не проверялся и не изменялся. Другие варианты написания EastLab не затрагивались.",
        "",
        "| Тип объекта | ID комментария | Совпадений | Фрагмент | Ссылка |",
        "|---|---:|---:|---|---|",
    ])
    if matched:
        for item in matched:
            lines.append(
                "| {kind} | {comment_id} | {count} | {excerpt} | [Открыть]({url}) |".format(
                    kind=markdown_cell(item["kind"]),
                    comment_id=item["database_id"] if item["database_id"] is not None else "—",
                    count=item["body"].count(TARGET_PHRASE),
                    excerpt=markdown_cell(excerpt(item["body"])),
                    url=item["url"],
                )
            )
    else:
        lines.append("| Совпадений не найдено | — | 0 | — | — |")

    os.makedirs("discussion-output", exist_ok=True)
    with open(REPORT_FILE, "w", encoding="utf-8") as report:
        report.write("\n".join(lines) + "\n")
    print(f"Report saved to: {REPORT_FILE}")
    print(f"Matching objects: {len(matched)}; exact occurrences: {total_matches}")


def process(token, number, apply, comment_id=None):
    discussion = get_discussion(token, number)
    targets = collect_targets(token, discussion)
    if comment_id is not None:
        targets = [item for item in targets if item["database_id"] == comment_id]
        if not targets:
            raise ReplacementError(
                f"Comment ID {comment_id} was not found in Discussion #{number}."
            )
    matched = [item for item in targets if TARGET_PHRASE in item["body"]]

    if not apply:
        write_report(number, "preview", targets)
        return

    replacements = 0
    for item in matched:
        updated_body = item["body"].replace(TARGET_PHRASE, REPLACEMENT_PHRASE)
        if item["kind"] == "Основное сообщение":
            update_discussion(token, item["node_id"], updated_body)
        else:
            update_comment(token, item["node_id"], updated_body)
        replacements += item["body"].count(TARGET_PHRASE)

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
        item["body"].count(TARGET_PHRASE) for item in refreshed_targets
    )
    write_report(number, "apply", targets, replacements, remaining)
    if remaining:
        raise ReplacementError(
            f"Replacement verification failed: {remaining} old phrase occurrence(s) remain."
        )


def main():
    global TARGET_PHRASE, REPLACEMENT_PHRASE
    parser = argparse.ArgumentParser(
        description="Preview or apply an exact phrase replacement in one GitHub Discussion."
    )
    parser.add_argument(
        "--mode", choices=("preview", "preview-all", "preview-multiline", "replace-multiline", "replace-test", "replace-discussion", "replace-all"), required=True
    )
    parser.add_argument("--discussion", type=int)
    parser.add_argument("--comment-id", type=int)
    parser.add_argument(
        "--search-text",
        default=os.environ.get("DISCUSSION_SEARCH_TEXT", TARGET_PHRASE),
        help="Exact text to find (defaults to the existing configured phrase).",
    )
    parser.add_argument(
        "--replacement-text",
        default=os.environ.get("DISCUSSION_REPLACEMENT_TEXT", REPLACEMENT_PHRASE),
        help="Replacement text (defaults to the existing configured phrase).",
    )
    args = parser.parse_args()

    if args.mode in ("preview-multiline", "replace-multiline"):
        args.search_text = args.search_text.replace("\\r\\n", "\n").replace("\\n", "\n").replace("\\r", "\r")
        args.replacement_text = args.replacement_text.replace("\\r\\n", "\n").replace("\\n", "\n").replace("\\r", "\r")

    TARGET_PHRASE = args.search_text
    REPLACEMENT_PHRASE = args.replacement_text
    if not TARGET_PHRASE:
        parser.error("--search-text must not be empty.")

    if args.mode in ("preview", "replace-test", "replace-discussion") and args.discussion is None:
        parser.error("--discussion is required for this mode.")
    if args.comment_id is not None and args.mode not in ("preview-multiline", "replace-multiline"):
        parser.error("--comment-id is supported only in multiline modes.")
    if args.comment_id is not None and args.discussion is None:
        parser.error("--discussion is required when --comment-id is used.")
    if args.comment_id is not None and args.comment_id < 1:
        parser.error("--comment-id must be a positive integer.")
    if args.mode in ("preview-multiline", "replace-multiline") and args.discussion is not None and args.discussion < 1:
        parser.error("--discussion must be a positive integer.")
    if args.discussion is not None and args.discussion < 1:
        parser.error("--discussion must be a positive integer.")
    if args.mode == "replace-test" and args.discussion != TEST_DISCUSSION_NUMBER:
        parser.error(
            f"replace-test is restricted to Discussion #{TEST_DISCUSSION_NUMBER}."
        )

    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        raise ReplacementError("GITHUB_TOKEN is not configured.")
    if args.mode == "preview-all":
        preview_all(token)
    elif args.mode == "replace-all":
        replace_all(token)
    elif args.mode == "preview-multiline":
        if args.discussion is None:
            preview_all(token, include_test=True)
        else:
            process(token, args.discussion, apply=False, comment_id=args.comment_id)
    elif args.mode == "replace-multiline":
        if args.discussion is None:
            replace_all(token, include_test=True)
        else:
            process(token, args.discussion, apply=True, comment_id=args.comment_id)
    else:
        process(token, args.discussion, apply=(args.mode in ("replace-test", "replace-discussion")))


if __name__ == "__main__":
    try:
        main()
    except ReplacementError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
