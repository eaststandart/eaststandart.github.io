#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Публикация проверенных изменений в комментариях GitHub Discussions."""

import os
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

GRAPHQL_URL = "https://api.github.com/graphql"
OWNER = "eaststandart"
REPOSITORY = "eaststandart.github.io"
BASE_DIR = Path("_actions/discussion_formatter/discussion")
PREPUBLISH_DIR = BASE_DIR / "_prepublish"
PUBLISHED_DIR = BASE_DIR / "_published"
TIMEOUT = 30


class PublishError(Exception):
    pass


def graphql(token, query, variables):
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
        "User-Agent": "GitHub-Discussion-Publisher",
    }
    try:
        response = requests.post(
            GRAPHQL_URL, json={"query": query, "variables": variables},
            headers=headers, timeout=TIMEOUT,
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as error:
        raise PublishError(f"GitHub API request failed: {error}") from error
    if not isinstance(payload, dict):
        raise PublishError("GitHub API returned an unexpected response.")
    if payload.get("errors"):
        details = "; ".join(
            item.get("message", str(item))
            for item in payload["errors"] if isinstance(item, dict)
        )
        raise PublishError(f"GitHub GraphQL error: {details}")
    return payload.get("data") or {}


def parse_frontmatter(text):
    match = re.match(r"\A---\r?\n(.*?)\r?\n---\r?\n", text, re.S)
    if not match:
        raise PublishError("Missing or invalid YAML frontmatter.")
    values = {}
    for line in match.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, separator, value = line.partition(":")
        if not separator:
            raise PublishError(f"Invalid frontmatter line: {line}")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values, text[match.end():], match.end()


def replace_frontmatter_value(frontmatter, key, value):
    pattern = re.compile(rf"(?m)^{re.escape(key)}\s*:.*$")
    replacement = f"{key}: {value}"
    if pattern.search(frontmatter):
        return pattern.sub(replacement, frontmatter, count=1)
    lines = frontmatter.splitlines()
    insert_at = len(lines) - 1 if lines and lines[-1].strip() == "---" else len(lines)
    lines.insert(insert_at, replacement)
    return "\n".join(lines) + "\n"


def extract_section_body(document, heading):
    heading_match = re.search(rf"(?m)^### {re.escape(heading)}\s*$", document)
    if not heading_match:
        raise PublishError(f"Missing section: {heading}")
    tail = document[heading_match.end():]
    tick = chr(96)
    opening_pattern = r"(?m)^[ \t]*(" + re.escape(tick * 3) + r"+)markdown[ \t]*\r?$"
    opening = re.search(opening_pattern, tail)
    if not opening:
        raise PublishError(f"Missing Markdown code block in section: {heading}")
    fence = opening.group(1)
    content_start = opening.end()
    if tail[content_start:content_start + 2] == "\r\n":
        content_start += 2
    elif tail[content_start:content_start + 1] == "\n":
        content_start += 1
    closing_pattern = r"(?m)^[ \t]*" + re.escape(fence) + r"[ \t]*$"
    closing = re.search(closing_pattern, tail[content_start:])
    if not closing:
        raise PublishError(f"Unclosed code block in section: {heading}")
    body = tail[content_start:content_start + closing.start()]
    if body.endswith("\r\n"):
        body = body[:-2]
    elif body.endswith("\n"):
        body = body[:-1]
    return body


def finalize_published_document(document):
    current_heading = re.search(
        r"(?m)^### Текущее отображение\s*$", document
    )
    formatted_heading = re.search(
        r"(?m)^### После форматирования\s*$", document
    )
    if not current_heading or not formatted_heading:
        raise PublishError("Missing publication sections.")
    if current_heading.start() >= formatted_heading.start():
        raise PublishError("Publication sections are in the wrong order.")

    return (
        document[:current_heading.start()]
        + "### Текущее отображение"
        + "\n"
        + document[formatted_heading.end():]
    )


def find_comment(token, discussion_number, comment_id):
    query = """
    query($owner: String!, $repo: String!, $number: Int!, $after: String) {
      repository(owner: $owner, name: $repo) {
        discussion(number: $number) {
          comments(first: 100, after: $after) {
            nodes {
              id databaseId body
              replies(first: 100) { nodes { id databaseId body } }
            }
            pageInfo { hasNextPage endCursor }
          }
        }
      }
    }
    """
    cursor = None
    while True:
        data = graphql(token, query, {
            "owner": OWNER, "repo": REPOSITORY,
            "number": discussion_number, "after": cursor,
        })
        discussion = (data.get("repository") or {}).get("discussion")
        if not discussion:
            raise PublishError(f"Discussion #{discussion_number} was not found.")
        connection = discussion.get("comments") or {}
        for comment in connection.get("nodes", []):
            candidates = [comment]
            candidates.extend((comment.get("replies") or {}).get("nodes", []))
            for candidate in candidates:
                if candidate.get("databaseId") == comment_id:
                    return candidate
        info = connection.get("pageInfo") or {}
        if not info.get("hasNextPage"):
            break
        next_cursor = info.get("endCursor")
        if not next_cursor or next_cursor == cursor:
            raise PublishError("GitHub returned an invalid pagination cursor.")
        cursor = next_cursor
    raise PublishError(
        f"Comment ID {comment_id} was not found in discussion #{discussion_number}."
    )


def update_comment(token, node_id, body):
    mutation = """
    mutation($input: UpdateDiscussionCommentInput!) {
      updateDiscussionComment(input: $input) {
        comment { id databaseId body url }
      }
    }
    """
    data = graphql(token, mutation, {"input": {"commentId": node_id, "body": body}})
    comment = (data.get("updateDiscussionComment") or {}).get("comment")
    if not comment or comment.get("body") != body:
        raise PublishError("GitHub did not confirm the requested comment update.")
    return comment


def normalize_line_endings(text):
    return text.replace("\r\n", "\n").replace("\r", "\n")


def publish_file(token, path):
    text = path.read_text(encoding="utf-8")
    values, document, frontmatter_end = parse_frontmatter(text)
    if values.get("published", "").lower() != "true":
        return False

    try:
        discussion_number = int(values["discussion_number"])
        comment_id = int(values["discussion_comment"])
    except (KeyError, ValueError) as error:
        raise PublishError(f"{path}: invalid discussion identifiers.") from error

    expected_body = extract_section_body(document, "Текущее отображение")
    new_body = extract_section_body(document, "После форматирования")

    PUBLISHED_DIR.mkdir(parents=True, exist_ok=True)
    destination = PUBLISHED_DIR / path.name
    if destination.exists():
        raise PublishError(f"Destination already exists: {destination}")

    current = find_comment(token, discussion_number, comment_id)
    if normalize_line_endings(current.get("body") or "") != normalize_line_endings(expected_body):
        raise PublishError(
            f"{path}: GitHub comment changed after preparation; publication skipped."
        )

    updated = update_comment(token, current["id"], new_body)
    if updated.get("databaseId") != comment_id:
        raise PublishError(f"{path}: GitHub returned an unexpected comment ID.")

    date = datetime.now(timezone.utc).date().isoformat()
    frontmatter = text[:frontmatter_end]
    frontmatter = replace_frontmatter_value(frontmatter, "published", "true")
    frontmatter = replace_frontmatter_value(frontmatter, "date", date)
    published_document = finalize_published_document(document)
    final_text = frontmatter + published_document

    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.write_text(final_text, encoding="utf-8")
    shutil.move(str(temporary), str(destination))
    path.unlink()
    print(f"Published #{discussion_number}/{comment_id}: {destination}")
    return True


def main():
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        raise PublishError("GITHUB_TOKEN is not configured.")
    PREPUBLISH_DIR.mkdir(parents=True, exist_ok=True)
    files = sorted(PREPUBLISH_DIR.glob("discussion-*.md"))
    published = 0
    for path in files:
        if publish_file(token, path):
            published += 1
    print(f"Files checked: {len(files)}")
    print(f"Comments published: {published}")


if __name__ == "__main__":
    try:
        main()
    except PublishError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
