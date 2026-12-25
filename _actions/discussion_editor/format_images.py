#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Форматирование фото- и видеоматериалов в комментариях GitHub Discussions."""

import argparse
import html
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

GRAPHQL_URL = "https://api.github.com/graphql"
OWNER = "eaststandart"
REPOSITORY = "eaststandart.github.io"
REPORT_FILE = Path("discussion-output/image-format-report.md")
TIMEOUT = 30
VIDEO_EXTENSIONS = ("mp4", "mov", "webm", "m4v", "avi", "mkv", "ogv")
TARGET_COMMENTS = (
    (63, 17766596), (63, 17929401), (75, 17905922), (74, 17904508),
    (73, 17903493), (72, 17902742), (71, 17902322), (69, 17882786),
    (68, 17825619), (67, 17814003), (64, 17785459), (65, 17785675),
    (19, 17443385), (19, 17443420),
)


class FormatError(Exception):
    pass


def graphql(token, query, variables):
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
        "User-Agent": "GitHub-Discussion-Media-Formatter",
    }
    try:
        response = requests.post(
            GRAPHQL_URL, json={"query": query, "variables": variables},
            headers=headers, timeout=TIMEOUT,
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as error:
        raise FormatError(f"GitHub API request failed: {error}") from error
    if not isinstance(payload, dict):
        raise FormatError("GitHub API returned an unexpected response.")
    if payload.get("errors"):
        details = "; ".join(
            item.get("message", str(item))
            for item in payload["errors"] if isinstance(item, dict)
        )
        raise FormatError(f"GitHub GraphQL error: {details}")
    return payload.get("data") or {}


def connection_nodes(token, query, variables, path):
    cursor = None
    while True:
        current = dict(variables)
        current["after"] = cursor
        data = graphql(token, query, current)
        value = data
        for key in path:
            value = value.get(key) if isinstance(value, dict) else None
        connection = value or {}
        yield from (node for node in connection.get("nodes", []) if isinstance(node, dict))
        info = connection.get("pageInfo") or {}
        if not info.get("hasNextPage"):
            return
        next_cursor = info.get("endCursor")
        if not next_cursor or next_cursor == cursor:
            raise FormatError("GitHub returned an invalid pagination cursor.")
        cursor = next_cursor


def discussions(token):
    query = """
    query($owner: String!, $repo: String!, $after: String) {
      repository(owner: $owner, name: $repo) {
        discussions(first: 100, after: $after, states: [OPEN, CLOSED]) {
          nodes { number title url }
          pageInfo { hasNextPage endCursor }
        }
      }
    }
    """
    yield from connection_nodes(
        token, query, {"owner": OWNER, "repo": REPOSITORY},
        ("repository", "discussions"),
    )


def comments(token, number):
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
    yield from connection_nodes(
        token, query, {"owner": OWNER, "repo": REPOSITORY, "number": number},
        ("repository", "discussion", "comments"),
    )


def replies(token, node_id):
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
    yield from connection_nodes(token, query, {"id": node_id}, ("node", "replies"))


def update_comment(token, node_id, body):
    mutation = """
    mutation($id: ID!, $body: String!) {
      updateDiscussionComment(input: {commentId: $id, body: $body}) {
        comment { databaseId url }
      }
    }
    """
    data = graphql(token, mutation, {"id": node_id, "body": body})
    result = data.get("updateDiscussionComment") or {}
    if not result.get("comment"):
        raise FormatError("GitHub did not confirm the comment update.")


def attrs(tag):
    result = {}
    pattern = r"""([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s/>]+))"""
    for match in re.finditer(pattern, tag):
        result[match.group(1).lower()] = html.unescape(
            next(value for value in match.groups()[1:] if value is not None)
        )
    return result


def anchor_ranges(body):
    return [
        (m.start(), m.end())
        for m in re.finditer(r"<a\b[^>]*>.*?</a\s*>", body, re.I | re.S)
    ]


def inside_anchor(start, end, ranges):
    return any(start >= left and end <= right for left, right in ranges)


def format_images(body):
    found = list(re.finditer(r"<img\b[^>]*>", body, re.I | re.S))
    protected = anchor_ranges(body)
    eligible = []
    for match in found:
        values = attrs(match.group(0))
        src = values.get("src", "").strip()
        if src and re.match(r"^https?://", src, re.I) and not inside_anchor(
            match.start(), match.end(), protected
        ):
            eligible.append((match, values))
    if not eligible:
        return body, 0, 0

    groups, current, previous_end = [], [], None
    for item in eligible:
        match = item[0]
        gap = body[previous_end:match.start()] if previous_end is not None else ""
        if current and gap and not gap.isspace():
            groups.append(current)
            current = []
        current.append(item)
        previous_end = match.end()
    if current:
        groups.append(current)

    replacements = []
    for group in groups:
        lines = ["<div>"]
        for match, values in group:
            src = values["src"]
            dimensions = []
            for key in ("width", "height"):
                if values.get(key):
                    dimensions.append(f'{key}="{html.escape(values[key], quote=True)}"')
            dimensions += ['alt=""', f'src="{html.escape(src, quote=True)}"']
            lines += [
                f'<a href="{html.escape(src, quote=True)}">',
                "  <img " + " ".join(dimensions) + " />",
                "</a>",
            ]
        lines.append("</div>")
        replacements.append((group[0][0].start(), group[-1][0].end(), "\n".join(lines)))

    result = body
    for start, end, replacement in reversed(replacements):
        result = result[:start] + replacement + result[end:]
    return result, len(eligible), len(groups)


def format_videos(body):
    suffixes = "|".join(VIDEO_EXTENSIONS)
    pattern = re.compile(
        r"(?<!!)\[([^\]]*)\]\((https?://[^)]+)\)", re.I
    )
    details_ranges = [
        (m.start(), m.end())
        for m in re.finditer(r"<details\b[^>]*>.*?</details\s*>", body, re.I | re.S)
    ]
    found = [
        m for m in pattern.finditer(body)
        if re.search(r"\.(" + suffixes + r")(?:[?#]|$)", m.group(2), re.I)
        and not any(m.start() >= left and m.end() <= right for left, right in details_ranges)
    ]
    if not found:
        return body, 0, 0

    groups, current, previous_end = [], [], None
    for match in found:
        gap = body[previous_end:match.start()] if previous_end is not None else ""
        if current and not gap.isspace():
            groups.append(current)
            current = []
        current.append(match)
        previous_end = match.end()
    if current:
        groups.append(current)

    replacements = []
    for group in groups:
        links = "\n\n".join(
            f"[{m.group(1)}]({m.group(2)})" for m in group
        )
        block = "\n".join([
            "<details>", " <summary>Смотреть видео-материалы 👀</summary>",
            "<p></p>", "", "<div>", "", links, "", "</div>", "</details>",
        ])
        replacements.append((group[0].start(), group[-1].end(), block))

    result = body
    for start, end, replacement in reversed(replacements):
        result = result[:start] + replacement + result[end:]
    return result, len(found), len(groups)


def format_body(body):
    updated, image_count, image_groups = format_images(body or "")
    updated, video_count, video_groups = format_videos(updated)
    return updated, {
        "images": image_count, "image_groups": image_groups,
        "videos": video_count, "video_groups": video_groups,
    }


def collect(token, args):
    targets = set(args.target_comment) if args.target_comment else None
    if targets is not None:
        numbers = sorted({number for number, _ in targets})
        selected_discussions = [{"number": number} for number in numbers]
    elif args.discussion:
        selected_discussions = [{"number": args.discussion}]
    else:
        selected_discussions = list(discussions(token))

    result, seen = [], set()
    for discussion in selected_discussions:
        number = discussion["number"]
        for comment in comments(token, number):
            nodes = [comment]
            if comment.get("id"):
                nodes.extend(replies(token, comment["id"]))
            for node in nodes:
                cid = node.get("databaseId")
                if targets is not None and (number, cid) not in targets:
                    continue
                if args.comment_id is not None and cid != args.comment_id:
                    continue
                key = (number, cid)
                if key in seen:
                    continue
                seen.add(key)
                result.append({
                    "number": number, "title": discussion.get("title", ""),
                    "node_id": node.get("id"), "id": cid,
                    "url": node.get("url", ""), "body": node.get("body") or "",
                })

    if targets is not None and targets - seen:
        missing = ", ".join(
            f"#{number}/{cid}" for number, cid in sorted(targets - seen)
        )
        raise FormatError(f"Target comments not found: {missing}")
    if args.comment_id is not None and not result:
        raise FormatError(f"Comment ID {args.comment_id} was not found.")
    return result


def code_block(value):
    return "~~~html\n" + (value or "") + "\n~~~"


def create_report(token, args):
    selected = collect(token, args)
    entries, image_total, video_total, changed, applied = [], 0, 0, 0, 0
    for item in selected:
        updated, counts = format_body(item["body"])
        image_total += counts["images"]
        video_total += counts["videos"]
        status = "без изменений" if updated == item["body"] else "требуется форматирование"
        if updated != item["body"]:
            changed += 1
            if args.apply:
                update_comment(token, item["node_id"], updated)
                applied += 1
                status = "изменено"
        entries.append((item, updated, counts, status))

    scope = "все дискуссии" if not args.discussion and not args.target_comment else (
        "указанные комментарии" if args.target_comment else f"дискуссия #{args.discussion}"
    )
    if args.comment_id:
        scope += f", комментарий ID {args.comment_id}"
    lines = [
        "# Отчёт форматирования фото- и видеоматериалов", "",
        f"- Репозиторий: {OWNER}/{REPOSITORY}",
        f"- Область: {scope}",
        f"- Сформировано: {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC}",
        f"- Проверено комментариев и ответов: {len(selected)}",
        f"- Найдено изображений: {image_total}",
        f"- Найдено видео-ссылок: {video_total}",
        f"- Комментариев с предлагаемыми изменениями: {changed}",
        f"- Фактически изменено: {applied}", "",
        "Предварительный режим не изменяет содержимое комментариев." if not args.apply
        else "Изменения применялись через GitHub GraphQL API.", "",
    ]
    for index, (item, updated, counts, status) in enumerate(entries, 1):
        lines += [
            f"## {index}. Дискуссия #{item['number']} · комментарий {item['id']}", "",
            f"- Статус: **{status}**",
            f"- Изображений: {counts['images']} (групп: {counts['image_groups']})",
            f"- Видео-ссылок: {counts['videos']} (групп: {counts['video_groups']})",
            f"- Ссылка: {item['url']}", "",
            "### Исходное содержимое", "", code_block(item["body"]), "",
            "### Предлагаемый результат", "", code_block(updated), "",
        ]
    REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)
    REPORT_FILE.write_text("\n".join(lines), encoding="utf-8")
    print(f"Comments checked: {len(selected)}")
    print(f"Images found: {image_total}")
    print(f"Video links found: {video_total}")
    print(f"Comments with proposed changes: {changed}")
    print(f"Comments updated: {applied}")
    print(f"Report saved to: {REPORT_FILE}")


def main():
    parser = argparse.ArgumentParser(
        description="Preview or apply media formatting in GitHub Discussions comments."
    )
    parser.add_argument("--discussion", type=int)
    parser.add_argument("--comment-id", type=int)
    parser.add_argument(
        "--target-comment", action="append", default=[],
        help="Exact target DISCUSSION:COMMENT_ID; may be repeated.",
    )
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if args.discussion is not None and args.discussion < 1:
        parser.error("--discussion must be positive.")
    if args.comment_id is not None and (
        args.comment_id < 1 or args.discussion is None
    ):
        parser.error("--comment-id requires a positive --discussion.")
    if args.target_comment and (args.discussion is not None or args.comment_id is not None):
        parser.error("--target-comment cannot be combined with --discussion or --comment-id.")
    parsed = []
    for value in args.target_comment:
        match = re.fullmatch(r"(\d+):(\d+)", value)
        if not match or int(match.group(1)) < 1 or int(match.group(2)) < 1:
            parser.error(f"Invalid target: {value}; expected DISCUSSION:COMMENT_ID.")
        parsed.append((int(match.group(1)), int(match.group(2))))
    args.target_comment = parsed

    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        raise FormatError("GITHUB_TOKEN is not configured.")
    create_report(token, args)


if __name__ == "__main__":
    try:
        main()
    except FormatError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
