#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read one GitHub Discussions comment and save its original Markdown."""

import argparse
import os
import sys
from pathlib import Path

import requests


GRAPHQL_URL = "https://api.github.com/graphql"
OWNER = "eaststandart"
REPOSITORY = "eaststandart.github.io"
OUTPUT_DIR = Path("discussion-output")
OUTPUT_FILE = OUTPUT_DIR / "discussion-comment.md"
REQUEST_TIMEOUT = 30


class DiscussionReadError(Exception):
    """Raised when a requested Discussion comment cannot be read."""


def graphql_request(token, query, variables):
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
        "User-Agent": "GitHub-Discussion-Reader",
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
            for item in payload["errors"]
            if isinstance(item, dict)
        )
        raise DiscussionReadError(f"GitHub GraphQL error: {details}")
    return payload.get("data") or {}


def read_comment(token, discussion_number, comment_id):
    query = """
    query(
      $owner: String!,
      $repo: String!,
      $number: Int!,
      $after: String
    ) {
      repository(owner: $owner, name: $repo) {
        discussion(number: $number) {
          title
          number
          comments(first: 100, after: $after) {
            nodes {
              databaseId
              body
              url
              createdAt
              author { login }
            }
            pageInfo {
              hasNextPage
              endCursor
            }
          }
        }
      }
    }
    """

    cursor = None
    discussion_title = None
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
        discussion = repository.get("discussion") if isinstance(repository, dict) else None
        if not isinstance(discussion, dict):
            raise DiscussionReadError(
                f"Discussion #{discussion_number} was not found or is not accessible."
            )

        discussion_title = discussion.get("title")
        connection = discussion.get("comments") or {}
        for comment in connection.get("nodes") or []:
            if isinstance(comment, dict) and comment.get("databaseId") == comment_id:
                return discussion_title, discussion, comment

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


def main():
    parser = argparse.ArgumentParser(
        description="Read the original Markdown of one GitHub Discussions comment."
    )
    parser.add_argument("--discussion", required=True, type=int)
    parser.add_argument("--comment-id", required=True, type=int)
    args = parser.parse_args()

    if args.discussion < 1 or args.comment_id < 1:
        parser.error("Discussion number and comment ID must be positive integers.")

    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        raise DiscussionReadError("GITHUB_TOKEN is not configured.")

    title, discussion, comment = read_comment(
        token, args.discussion, args.comment_id
    )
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


if __name__ == "__main__":
    try:
        main()
    except DiscussionReadError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
