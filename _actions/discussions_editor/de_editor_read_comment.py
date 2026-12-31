#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  de_editor_read_comment.py
@about   Самостоятельный модуль режима Editor / read-comment.
@purpose Проверяет параметры запроса, получает Markdown комментария GitHub Discussion и формирует результат для редактора.
@author  EastLab
@version 1.0.0
"""

import re

import requests


GRAPHQL_URL = "https://api.github.com/graphql"
OWNER = "eaststandart"
REPOSITORY = "eaststandart.github.io"
REQUEST_TIMEOUT = 30


class EditorError(Exception):
    """Ошибка выполнения режима Editor / read-comment."""


class DiscussionCommentError(Exception):
    """Raised when a Discussion comment cannot be read."""


def graphql_request(token, query, variables):
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
        "User-Agent": "EastLab-Discussion-Comment-Reader",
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
        raise DiscussionCommentError(
            f"GitHub API request failed: {error}"
        ) from error

    try:
        payload = response.json()
    except ValueError as error:
        raise DiscussionCommentError(
            "GitHub API returned invalid JSON."
        ) from error

    if not isinstance(payload, dict):
        raise DiscussionCommentError(
            "GitHub API returned an unexpected response."
        )

    if payload.get("errors"):
        details = "; ".join(
            item.get("message", str(item))
            for item in payload["errors"]
            if isinstance(item, dict)
        )
        raise DiscussionCommentError(f"GitHub GraphQL error: {details}")

    data = payload.get("data")
    if not isinstance(data, dict):
        raise DiscussionCommentError(
            "GitHub API response does not contain valid data."
        )
    return data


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
        data = graphql_request(
            token,
            query,
            {
                "owner": OWNER,
                "repo": REPOSITORY,
                "number": discussion_number,
                "after": cursor,
            },
        )

        repository = data.get("repository")
        discussion = (
            repository.get("discussion")
            if isinstance(repository, dict)
            else None
        )
        if not isinstance(discussion, dict):
            raise DiscussionCommentError(
                f"Discussion #{discussion_number} was not found or is not accessible."
            )

        connection = discussion.get("comments")
        if not isinstance(connection, dict):
            raise DiscussionCommentError(
                "GitHub API response does not contain the Discussion comments connection."
            )

        nodes = connection.get("nodes")
        page_info = connection.get("pageInfo")
        if not isinstance(nodes, list) or not isinstance(page_info, dict):
            raise DiscussionCommentError(
                "GitHub API returned an invalid comments connection."
            )

        for comment in nodes:
            if not isinstance(comment, dict):
                raise DiscussionCommentError(
                    "GitHub API returned an invalid comment item."
                )
            if comment.get("databaseId") == comment_id:
                return discussion.get("title"), discussion, comment

        has_next_page = page_info.get("hasNextPage")
        if not isinstance(has_next_page, bool):
            raise DiscussionCommentError(
                "GitHub API returned invalid pagination information."
            )
        if not has_next_page:
            break

        next_cursor = page_info.get("endCursor")
        if not next_cursor or next_cursor == cursor:
            raise DiscussionCommentError(
                "GitHub returned an invalid pagination cursor."
            )
        cursor = next_cursor

    raise DiscussionCommentError(
        f"Comment ID {comment_id} was not found in Discussion #{discussion_number}."
    )


def read_one_comment(token, discussion_number, comment_id):
    if not isinstance(token, str) or not token.strip():
        raise DiscussionCommentError("GitHub token is not configured.")
    if (
        isinstance(discussion_number, bool)
        or not isinstance(discussion_number, int)
        or discussion_number < 1
    ):
        raise DiscussionCommentError(
            "discussion_number must be a positive integer."
        )
    if (
        isinstance(comment_id, bool)
        or not isinstance(comment_id, int)
        or comment_id < 1
    ):
        raise DiscussionCommentError(
            "comment_id must be a positive integer."
        )

    title, discussion, comment = read_comment(
        token,
        discussion_number,
        comment_id,
    )
    body = comment.get("body")
    if not isinstance(body, str):
        raise DiscussionCommentError(
            "GitHub did not return the comment Markdown body."
        )

    author = comment.get("author")
    if not isinstance(author, dict):
        author = {}

    metadata = {
        "discussion_title": title,
        "discussion_number": discussion["number"],
        "comment_id": comment["databaseId"],
        "author": author.get("login") or "unknown",
        "created_at": comment.get("createdAt", "unknown"),
        "url": comment.get("url", ""),
    }
    return body, metadata


def run_read_comment(token, discussion_number, comment_id):
    """Читает один комментарий для режима Editor / read-comment."""
    if not isinstance(token, str) or not token.strip():
        raise EditorError("GitHub token is not configured.")

    identifiers = {}
    for name, value in (
        ("discussion_number", discussion_number),
        ("comment_id", comment_id),
    ):
        if isinstance(value, bool) or not re.fullmatch(r"\d+", str(value)):
            raise EditorError(f"{name} must be a positive integer.")
        number = int(value)
        if str(value).strip() != str(number) or number < 1:
            raise EditorError(f"{name} must be a positive integer.")
        identifiers[name] = number

    try:
        content, metadata = read_one_comment(
            token=token.strip(),
            discussion_number=identifiers["discussion_number"],
            comment_id=identifiers["comment_id"],
        )
    except DiscussionCommentError as error:
        raise EditorError(str(error)) from error

    return {
        "mode": "read-comment",
        "filename": "discussion-comment.md",
        "content": content,
        "metadata": metadata,
    }
