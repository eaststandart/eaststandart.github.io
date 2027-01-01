#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  dee_format_getdata.py
@about   Получение данных GitHub Discussions для Editor Format.
@purpose Загружает дискуссии, комментарии и ответы, выбранные для обработки.
@author  EastLab
@version 1.0.0
"""

import re
import de_github_api
import requests

GRAPHQL_URL = "https://api.github.com/graphql"
OWNER = "eaststandart"
REPOSITORY = "eaststandart.github.io"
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
        response = de_github_api.graphql_response(
            token, query, variables, "GitHub-Discussion-Formatter"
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

def collect(token, args):
    targets = set(args.target_comment) if args.target_comment else None
    excluded_comments = set(getattr(args, "excluded_comments", set()))
    excluded_discussions = set(getattr(args, "excluded_discussions", set()))
    ignored_targets = set()
    ignored_selected_comment = False
    if targets is not None:
        ignored_targets.update(pair for pair in targets if pair[1] in excluded_comments)
        ignored_targets.update(pair for pair in targets if pair[0] in excluded_discussions)
        numbers = sorted({number for number, _ in targets})
        selected_discussions = [{"number": number} for number in numbers]
    elif args.discussion:
        selected_discussions = [{"number": args.discussion}]
    else:
        selected_discussions = list(discussions(token))

    result, seen = [], set()
    for discussion in selected_discussions:
        number = discussion["number"]
        if number in excluded_discussions:
            if args.comment_id is not None:
                ignored_selected_comment = True
            continue
        for comment in comments(token, number):
            nodes = [comment]
            if comment.get("id"):
                nodes.extend(replies(token, comment["id"]))
            for node in nodes:
                cid = node.get("databaseId")
                key = (number, cid)
                if cid in excluded_comments:
                    if targets is not None and key in targets:
                        ignored_targets.add(key)
                    if args.comment_id is not None and cid == args.comment_id:
                        ignored_selected_comment = True
                    continue
                if targets is not None and key not in targets:
                    continue
                if args.comment_id is not None and cid != args.comment_id:
                    continue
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

    missing_targets = targets - seen - ignored_targets if targets is not None else set()
    if missing_targets:
        missing = ", ".join(
            f"#{number}/{cid}" for number, cid in sorted(missing_targets)
        )
        raise FormatError(f"Target comments not found: {missing}")
    if args.comment_id is not None and not result and not ignored_selected_comment:
        raise FormatError(f"Comment ID {args.comment_id} was not found.")
    return result
