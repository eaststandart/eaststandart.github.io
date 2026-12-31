#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  der_preview.py
@about   Предварительный просмотр совпадений в GitHub Discussions.
@purpose Проверяет совпадения в GitHub Discussions и формирует Markdown-отчёт без изменения содержимого.
@author  EastLab
@version 1.0.0
"""

import contextlib
import os
import re
import sys
from datetime import datetime, timezone

import requests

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


def report_code_lines(value):
    normalized = value.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    if normalized.endswith("\n"):
        lines.pop()
    return lines


def write_all_preview_report(results, search_text, replacement_text, text_mode):
    total_objects = 0
    total_occurrences = 0
    discussions_with_matches = 0
    matched_by_discussion = []

    for discussion, targets in results:
        matched = [
            item for item in targets
            if count_matches(item["body"], search_text, text_mode)
        ]
        occurrences = sum(
            count_matches(item["body"], search_text, text_mode)
            for item in matched
        )
        matched_by_discussion.append((discussion, matched))
        total_objects += len(matched)
        total_occurrences += occurrences
        if matched:
            discussions_with_matches += 1

    normalized_search = REPORT_SEARCH_TEXT.replace("\r\n", "\n").replace("\r", "\n")
    lines = [
        "---",
        f"repo: {REPOSITORY}",
        "title: Отчёт о предварительном просмотре замены",
        f"data: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        "---",
        "### Параметры отчёта",
        "",
        "- Режим: предварительный просмотр",
        "- Область поиска: все открытые и закрытые дискуссии",
        f"- Формат поиска: {text_mode}",
        "- Поисковый текст:",
        "  ```text",
        *[f"  {line}" for line in report_code_lines(normalized_search)],
        "  ```",
        *([f"- Текст для замены: {replacement_text_label(replacement_text)}"] if replacement_text == "" else [
            "- Текст для замены:",
            "  ```text",
            *[f"  {line}" for line in report_code_lines(replacement_text)],
            "  ```",
        ]),
        "- Условия поиска: с учётом регистра.",
        f"- Проверено дискуссий: {len(results)}",
        f"- Проверено комментариев: {sum(1 for _, targets in results for item in targets if item['kind'] == 'Комментарий')}",
        f"- Проверено ответов: {sum(1 for _, targets in results for item in targets if item['kind'] == 'Ответ')}",
        f"- Дискуссий с совпадениями: {discussions_with_matches}",
        f"- Объектов с совпадениями: {total_objects}",
        f"- Найдено вхождений: {total_occurrences}",
        "",
        "| Дискуссия | Найдено в | Как было | Как стало |",
        "|---|---|---|---|",
    ]

    for discussion, matched in matched_by_discussion:
        for item in matched:
            count = count_matches(item["body"], search_text, text_mode)
            before, after = replacement_contexts(
                item["body"], search_text, replacement_text, text_mode
            )
            lines.append(
                "| {discussion} | {found_in} | {before} | {after} |".format(
                    discussion=discussion_cell(discussion["number"], item),
                    found_in=found_in_cell(item, count),
                    before=markdown_cell(before),
                    after=markdown_cell(after),
                )
            )

    os.makedirs("discussion-output", exist_ok=True)
    with open(REPORT_FILE, "w", encoding="utf-8") as report:
        report.write("\n".join(lines) + "\n")
    print(
        f"Checked discussions: {len(results)}; matching discussions: "
        f"{discussions_with_matches}; matching objects: {total_objects}; "
        f"exact occurrences: {total_occurrences}"
    )


def write_all_apply_report(results, search_text, replacement_text, replacements, remaining, text_mode):
    checked_comments = sum(
        1 for _, targets in results
        for item in targets if item["kind"] == "Комментарий"
    )
    checked_replies = sum(
        1 for _, targets in results
        for item in targets if item["kind"] == "Ответ"
    )
    matched_by_discussion = [
        [
            item for item in targets
            if count_matches(item["body"], search_text, text_mode)
        ]
        for _, targets in results
    ]
    discussions_with_matches = sum(bool(items) for items in matched_by_discussion)
    objects_with_matches = sum(len(items) for items in matched_by_discussion)
    total_occurrences = sum(
        count_matches(item["body"], search_text, text_mode)
        for items in matched_by_discussion
        for item in items
    )
    lines = [
        "---",
        f"repo: {REPOSITORY}",
        "title: Отчёт о замене текста",
        f"data: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        "---",
        "### Параметры отчёта",
        "",
        "- Режим: замена",
        "- Область поиска: все открытые и закрытые дискуссии",
        f"- Формат поиска: {text_mode}",
        "- Поисковый текст:",
        "  ```text",
        *[f"  {line}" for line in report_code_lines(REPORT_SEARCH_TEXT)],
        "  ```",
        *([f"- Текст для замены: {replacement_text_label(replacement_text)}"] if replacement_text == "" else [
            "- Текст для замены:",
            "  ```text",
            *[f"  {line}" for line in report_code_lines(replacement_text)],
            "  ```",
        ]),
        "- Условия поиска: с учётом регистра.",
        f"- Проверено дискуссий: {len(results)}",
        f"- Проверено комментариев: {checked_comments}",
        f"- Проверено ответов: {checked_replies}",
        f"- Дискуссий с совпадениями: {discussions_with_matches}",
        f"- Объектов с совпадениями: {objects_with_matches}",
        f"- Найдено вхождений: {total_occurrences}",
        f"- Выполнено замен: {replacements}",
        f"- Повторная проверка: {'совпадений не осталось' if remaining == 0 else 'осталось совпадений — ' + str(remaining)}",
        "",
        "Заменялся только указанный текст в основном сообщении, комментариях и ответах.",
        "",
    ]
    if replacements:
        lines.extend([
            "| Дискуссия | Найдено в | Как было | Как стало |",
            "|---|---|---|---|",
        ])
    for discussion, targets in results:
        changed = [
            item for item in targets
            if count_matches(item["body"], search_text, text_mode)
        ]
        if not changed:
            continue
        for item in changed:
            count = count_matches(item["body"], search_text, text_mode)
            before, after = replacement_contexts(
                item["body"], search_text, replacement_text, text_mode
            )
            lines.append(
                "| {discussion} | {found_in} | {before} | {after} |".format(
                    discussion=discussion_cell(discussion["number"], item),
                    found_in=found_in_cell(item, count),
                    before=markdown_cell(before),
                    after=markdown_cell(after),
                )
            )
    os.makedirs("discussion-output", exist_ok=True)
    with open(REPORT_FILE, "w", encoding="utf-8") as report:
        report.write("\n".join(lines) + "\n")
    print(
        f"Checked discussions: {len(results)}; replacements: {replacements}; "
        f"remaining old occurrences: {remaining}"
    )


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


def process_all(token, search_text, replacement_text, apply, text_mode):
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


def markdown_cell(value):
    return str(value or "").replace("|", r"\|").replace("\r", " ").replace("\n", " ").strip()

def replacement_text_label(value):
    if value == "":
        return "пустая строка (совпадение удаляется)"
    return markdown_cell(value)


def discussion_cell(number, item):
    value = f"[{number}]({item.get('discussion_url', '')})"
    if item["database_id"] is not None:
        value += f"-[{item['database_id']}]({item['url']})"
    return value


def found_in_cell(item, count):
    return f"{markdown_cell(item['kind'])} / {count}"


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


def write_report(number, mode, targets, replacements=0, remaining=None, text_mode="string"):
    matched = [item for item in targets if count_matches(item["body"], TARGET_PHRASE, text_mode)]
    total_matches = sum(count_matches(item["body"], TARGET_PHRASE, text_mode) for item in matched)
    lines = [
        "---",
        f"repo: {REPOSITORY}",
        f"title: Отчёт о {'предварительном просмотре замены' if mode == 'preview' else 'замене текста'}",
        f"data: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        "---",
        "### Параметры отчёта",
        "",
        f"- Режим: {'предварительный просмотр' if mode == 'preview' else 'замена'}",
        f"- Область поиска: дискуссия #{number}",
        f"- Формат поиска: {text_mode}",
        "- Поисковый текст:",
        "  ```text",
        *[f"  {line}" for line in report_code_lines(REPORT_SEARCH_TEXT)],
        "  ```",
        "- Условия поиска: с учётом регистра.",
        f"- Проверено дискуссий: 1",
        f"- Проверено комментариев: {sum(1 for item in targets if item['kind'] == 'Комментарий')}",
        f"- Проверено ответов: {sum(1 for item in targets if item['kind'] == 'Ответ')}",
        f"- Дискуссий с совпадениями: {1 if matched else 0}",
        f"- Объектов с совпадениями: {len(matched)}",
        f"- Найдено вхождений: {total_matches}",
    ]
    if mode == "preview":
        lines.extend([
            *([f"- Текст для замены: {replacement_text_label(REPLACEMENT_PHRASE)}"] if REPLACEMENT_PHRASE == "" else [
                "- Текст для замены:",
                "  ```text",
                *[f"  {line}" for line in report_code_lines(REPLACEMENT_PHRASE)],
                "  ```",
            ]),
        ])
    else:
        lines.extend([
            *([f"- Текст для замены: {replacement_text_label(REPLACEMENT_PHRASE)}"] if REPLACEMENT_PHRASE == "" else [
                "- Текст для замены:",
                "  ```text",
                *[f"  {line}" for line in report_code_lines(REPLACEMENT_PHRASE)],
                "  ```",
            ]),
            f"- Выполнено замен: {replacements}",
            f"- Повторная проверка: {'совпадений не осталось' if remaining == 0 else 'осталось совпадений — ' + str(remaining)}",
        ])
    lines.extend([
        "",
        "| Дискуссия | Найдено в | Как было | Как стало |",
        "|---|---|---|---|",
    ])
    if matched:
        for item in matched:
            count = count_matches(item["body"], TARGET_PHRASE, text_mode)
            before, after = replacement_contexts(
                item["body"], TARGET_PHRASE, REPLACEMENT_PHRASE, text_mode
            )
            lines.append(
                "| {discussion} | {found_in} | {before} | {after} |".format(
                    discussion=discussion_cell(number, item),
                    found_in=found_in_cell(item, count),
                    before=markdown_cell(before),
                    after=markdown_cell(after),
                )
            )
    else:
        lines.append(
            "| [{number}](https://github.com/{owner}/{repository}/discussions/{number}) | Совпадений не найдено | — | — |".format(
                number=number,
                owner=OWNER,
                repository=REPOSITORY,
            )
        )

    os.makedirs("discussion-output", exist_ok=True)
    with open(REPORT_FILE, "w", encoding="utf-8") as report:
        report.write("\n".join(lines) + "\n")
    print(f"Report saved to: {REPORT_FILE}")
    print(f"Matching objects: {len(matched)}; exact occurrences: {total_matches}")


def process(token, number, apply, comment_id=None, text_mode="string"):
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

    if mode not in ("preview", "replace"):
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
                process_all(
                    token,
                    TARGET_PHRASE,
                    REPLACEMENT_PHRASE,
                    apply=(mode == "replace"),
                    text_mode=text_mode,
                )
            else:
                process(
                    token,
                    discussion_number,
                    apply=(mode == "replace"),
                    comment_id=comment_id,
                    text_mode=text_mode,
                )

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
