#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Форматирование фото- и видеоматериалов в комментариях GitHub Discussions."""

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
CHANGE_DIR = Path("_actions/discussion_formatter/discussion")
TIMEOUT = 30
VIDEO_EXTENSIONS = ("mp4", "mov", "webm", "m4v", "avi", "mkv", "ogv")


class FormatError(Exception):
    pass


def graphql(token, query, variables):
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
        "User-Agent": "GitHub-Discussion-Formatter",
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
        yield from (
            node for node in connection.get("nodes", [])
            if isinstance(node, dict)
        )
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
            nodes { id databaseId body url createdAt }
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
            nodes { id databaseId body url createdAt }
            pageInfo { hasNextPage endCursor }
          }
        }
      }
    }
    """
    yield from connection_nodes(token, query, {"id": node_id}, ("node", "replies"))


def attrs(tag):
    result = {}
    pattern = r"""([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s/>]+))"""
    for match in re.finditer(pattern, tag):
        result[match.group(1).lower()] = next(
            value for value in match.groups()[1:] if value is not None
        )
    return result


def anchor_ranges(body):
    return [
        (match.start(), match.end())
        for match in re.finditer(r"<a\b[^>]*>.*?</a\s*>", body, re.I | re.S)
    ]


def inside_ranges(start, end, ranges):
    return any(start >= left and end <= right for left, right in ranges)


def inside_tag_content(body, position, tag):
    before = body[:position]
    opens = len(re.findall(r"<" + tag + r"\b[^>]*>", before, re.I))
    closes = len(re.findall(r"</" + tag + r"\s*>", before, re.I))
    return opens > closes


def next_content_needs_photo_separator(body, end, start):
    # Не добавляем разделитель внутри существующих HTML-контейнеров.
    if inside_tag_content(body, start, "p") or inside_tag_content(body, start, "details"):
        return False

    following = body[end:]
    stripped = following.lstrip()
    if not stripped:
        return False
    if re.match(r"^(?:#{1,6}\s|<h[1-6]\b)", stripped, re.I):
        return False
    if re.match(r"^(?:<p\b[^>]*>\s*</p\s*>|<br\b|&thinsp;)", stripped, re.I):
        return False
    if re.match(r"^(?:</p\s*>|</details\s*>)", stripped, re.I):
        return False
    return True


def format_images(body):
    found = list(re.finditer(r"<img\b[^>]*>", body, re.I | re.S))
    protected = anchor_ranges(body)
    eligible = []
    for match in found:
        values = attrs(match.group(0))
        src = values.get("src", "").strip()
        if (
            src and re.match(r"^https?://", src, re.I)
            and not inside_ranges(match.start(), match.end(), protected)
            and not inside_tag_content(body, match.start(), "p")
            and not inside_tag_content(body, match.start(), "details")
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
            src = values["src"].strip()
            dimensions = []
            for key in ("width", "height"):
                if values.get(key):
                    dimensions.append(
                        f'{key}="{values[key]}"'
                    )
            alt = values.get("alt", "")
            dimensions.extend([
                f'alt="{alt}"',
                f'src="{src}"',
            ])
            lines.extend([
                f'<a href="{src}">',
                "  <img " + " ".join(dimensions) + " />",
                "</a>",
            ])
        lines.append("</div>")
        replacement = "\n".join(lines)

        group_end = group[-1][0].end()
        if next_content_needs_photo_separator(body, group_end, group[0][0].start()):
            trailing = re.match(r"[ \t\r\n]*", body[group_end:])
            whitespace_end = group_end + (trailing.end() if trailing else 0)
            replacement += "\n<p></p>\n\n"
            replacements.append((
                group[0][0].start(), whitespace_end, replacement
            ))
        else:
            replacements.append((
                group[0][0].start(), group_end, replacement
            ))

    result = body
    for start, end, replacement in reversed(replacements):
        result = result[:start] + replacement + result[end:]
    return result, len(eligible), len(groups)


def format_videos(body):
    suffixes = "|".join(VIDEO_EXTENSIONS)
    pattern = re.compile(r"(?<!!)\[([^\]]*)\]\((https?://[^)]+)\)", re.I)
    details_ranges = [
        (match.start(), match.end())
        for match in re.finditer(
            r"<details\b[^>]*>.*?</details\s*>", body, re.I | re.S
        )
    ]
    found = [
        match for match in pattern.finditer(body)
        if (re.search(r"\.(" + suffixes + r")(?:[?#]|$)", match.group(2), re.I)
            or re.match(r"\s*▶", match.group(1)))
        and not inside_ranges(match.start(), match.end(), details_ranges)
    ]
    if not found:
        return body, 0, 0

    groups, current, previous_end = [], [], None
    for match in found:
        gap = body[previous_end:match.start()] if previous_end is not None else ""
        if current and gap and not gap.isspace():
            groups.append(current)
            current = []
        current.append(match)
        previous_end = match.end()
    if current:
        groups.append(current)

    replacements = []
    for group in groups:
        links = "\n\n".join(
            f"[{match.group(1)}]({match.group(2)})" for match in group
        )
        block = "\n".join([
            "<details>",
            " <summary>Смотреть видео-материалы 👀</summary>",
            "<p></p>",
            "",
            "<div>",
            "",
            links,
            "",
            "</div>",
            "</details>",
        ])
        replacements.append((
            group[0].start(), group[-1].end(), block
        ))

    result = body
    for start, end, replacement in reversed(replacements):
        result = result[:start] + replacement + result[end:]
    return result, len(found), len(groups)


def ensure_blank_line_after_headings(body):
    lines = body.splitlines(keepends=True)
    result = []
    fence_char = None
    fence_length = 0

    for index, line in enumerate(lines):
        stripped = line.lstrip()
        fence = re.match(r"(`{3,}|~{3,})", stripped)

        if fence_char is None and fence:
            fence_char = fence.group(1)[0]
            fence_length = len(fence.group(1))
            result.append(line)
            continue

        if fence_char is not None:
            result.append(line)
            if (
                fence
                and fence.group(1)[0] == fence_char
                and len(fence.group(1)) >= fence_length
            ):
                fence_char = None
                fence_length = 0
            continue

        result.append(line)
        if re.match(r"^#{1,6}(?:[ \t]+|$)", line.rstrip("\r\n")):
            if index + 1 < len(lines) and lines[index + 1].strip():
                result.append("\n")

    return "".join(result)


def format_body(body):
    updated, image_count, image_groups = format_images(body or "")
    updated, video_count, video_groups = format_videos(updated)
    updated = ensure_blank_line_after_headings(updated)
    return updated, {
        "images": image_count,
        "image_groups": image_groups,
        "videos": video_count,
        "video_groups": video_groups,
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
                    "number": number,
                    "title": discussion.get("title", ""),
                    "node_id": node.get("id"),
                    "id": cid,
                    "url": node.get("url", ""),
                    "created_at": node.get("createdAt", ""),
                    "body": node.get("body") or "",
                })

    if targets is not None and targets - seen:
        missing = ", ".join(
            f"#{number}/{cid}" for number, cid in sorted(targets - seen)
        )
        raise FormatError(f"Target comments not found: {missing}")
    if args.comment_id is not None and not result:
        raise FormatError(f"Comment ID {args.comment_id} was not found.")
    return result


def markdown_code_block(value):
    text = value or ""
    runs = [len(match.group(0)) for match in re.finditer(r"`+", text)]
    fence = "`" * max(3, (max(runs) + 1) if runs else 3)
    return fence + "markdown\n" + text + "\n" + fence


def current_display_matches(existing, body):
    """Сравнивает отображение комментария без учёта завершающих переводов строк."""
    section_pattern = re.compile(
        r"(### Текущее отображение[ \t]*\n[ \t]*\n)"
        r"(.*?)"
        r"(\n[ \t]*\n### (?:После обработки|После форматирования))",
        re.S,
    )
    match = section_pattern.search(existing)
    if not match:
        raise FormatError("Cannot safely read the current-display section.")

    def extract_body(block):
        normalized = block.replace("\r\n", "\n").replace("\r", "\n")
        code_match = re.fullmatch(
            r"(?P<fence>\x60{3,})markdown\n(?P<body>.*)\n(?P=fence)",
            normalized,
            re.S,
        )
        return code_match.group("body").rstrip("\n") if code_match else None

    current_body = extract_body(match.group(2))
    expected_body = extract_body(markdown_code_block(body))
    return current_body is not None and current_body == expected_body


def update_current_display(existing, body):
    section_pattern = re.compile(
        r"(### Текущее отображение[ \t]*\n[ \t]*\n)"
        r"(.*?)"
        r"(\n[ \t]*\n### (?:После обработки|После форматирования))",
        re.S,
    )
    match = section_pattern.search(existing)
    if not match:
        raise FormatError("Cannot safely update the current-display section.")

    refreshed = (
        existing[:match.start(2)]
        + markdown_code_block(body)
        + existing[match.end(2):]
    )
    refreshed = re.sub(
        r"(?m)^[ \t]*(?:current_body_ends_with_newline|formatted_body_ends_with_newline):[^\n]*\n?",
        "",
        refreshed,
    )
    return refreshed


def create_change_file(item, updated):
    number = item["number"]
    comment_id = item["id"]
    resource = item["url"] or (
        f"https://github.com/{OWNER}/{REPOSITORY}/discussions/"
        f"{number}#discussioncomment-{comment_id}"
    )
    lines = [
        "---",
        f"discussion_number: {number}",
        f"discussion_comment: {comment_id}",
        f'resource: "{resource}"',
        "published: false",
        "---",
        "",
        "### Текущее отображение",
        "",
        markdown_code_block(item["body"]),
        "",
        "### После форматирования",
        "",
        markdown_code_block(updated),
        "",
    ]
    directory = CHANGE_DIR / "_prepublish"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"discussion-{number}-{comment_id}.md"
    if path.exists():
        existing = path.read_text(encoding="utf-8")
        refreshed = update_current_display(existing, item["body"])
        if refreshed == existing:
            print(f"Unchanged: {path}")
            return "unchanged"
        path.write_text(refreshed, encoding="utf-8")
        print(f"Updated current display (preserved formatted section): {path}")
        return "updated"
    if updated == item["body"]:
        return "unchanged"
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Created: {path}")
    return "created"


def create_change_files(token, args):
    selected = collect(token, args)
    image_total = video_total = changed = created = updated_files = 0

    for item in selected:
        updated, counts = format_body(item["body"])
        image_total += counts["images"]
        video_total += counts["videos"]
        if updated != item["body"]:
            changed += 1
        status = create_change_file(item, updated)
        if status == "created":
            created += 1
        elif status == "updated":
            updated_files += 1

    print(f"Comments checked: {len(selected)}")
    print(f"Images found for formatting: {image_total}")
    print(f"Video links found for formatting: {video_total}")
    print(f"Comments with proposed changes: {changed}")
    print(f"New preparation files created: {created}")
    print(f"Existing preparation files refreshed: {updated_files}")
    print("Comments updated: 0 (preparation-only mode)")




def main():
    parser = argparse.ArgumentParser(
        description="Preview media formatting in GitHub Discussions comments; never changes comments."
    )
    parser.add_argument("--discussion", type=int)
    parser.add_argument("--comment-id", type=int)
    parser.add_argument(
        "--target-comment",
        action="append",
        default=[],
        help="Exact target DISCUSSION:COMMENT_ID; may be repeated.",
    )
    args = parser.parse_args()

    if args.discussion is not None and args.discussion < 1:
        parser.error("--discussion must be positive.")
    if args.comment_id is not None and (
        args.comment_id < 1 or args.discussion is None
    ):
        parser.error("--comment-id requires a positive --discussion.")
    if args.target_comment and (
        args.discussion is not None or args.comment_id is not None
    ):
        parser.error(
            "--target-comment cannot be combined with --discussion or --comment-id."
        )

    parsed = []
    for value in args.target_comment:
        match = re.fullmatch(r"(\d+):(\d+)", value)
        if not match or int(match.group(1)) < 1 or int(match.group(2)) < 1:
            parser.error(
                f"Invalid target: {value}; expected DISCUSSION:COMMENT_ID."
            )
        parsed.append((int(match.group(1)), int(match.group(2))))
    args.target_comment = parsed

    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        raise FormatError("GITHUB_TOKEN is not configured.")
    create_change_files(token, args)


if __name__ == "__main__":
    try:
        main()
    except FormatError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
