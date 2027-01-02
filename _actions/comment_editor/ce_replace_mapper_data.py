#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  ce_replace_mapper_data.py
@about   Получение данных GitHub Discussions для Replacer Mapper.
@purpose Загружает дискуссии, комментарии и ответы через GitHub GraphQL API.
@author  EastLab
@version 1.0.0
"""

import ce_github_api
import requests

GRAPHQL_URL = "https://api.github.com/graphql"
OWNER = "eaststandart"
REPOSITORY = "eaststandart.github.io"
REQUEST_TIMEOUT = 30


class DiscussionMapError(Exception):
    """Raised when a Discussions occurrence map cannot be built."""


def graphql_request(token, query, variables):
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
        "User-Agent": "EastLab-Discussion-Map-Builder",
    }
    try:
        response = ce_github_api.graphql_response(
            token, query, variables, "EastLab-Discussion-Map-Builder"
        )
        response.raise_for_status()
    except requests.RequestException as error:
        raise DiscussionMapError(
            f"GitHub API request failed: {error}"
        ) from error

    try:
        payload = response.json()
    except ValueError as error:
        raise DiscussionMapError(
            "GitHub API returned invalid JSON."
        ) from error

    if not isinstance(payload, dict):
        raise DiscussionMapError(
            "GitHub API returned an unexpected response."
        )

    if payload.get("errors"):
        details = "; ".join(
            item.get("message", str(item))
            for item in payload["errors"]
            if isinstance(item, dict)
        )
        raise DiscussionMapError(f"GitHub GraphQL error: {details}")

    data = payload.get("data")
    if not isinstance(data, dict):
        raise DiscussionMapError(
            "GitHub API response does not contain valid data."
        )
    return data


def paginated_connection(token, query, variables, connection_path):
    cursor = None
    while True:
        current_variables = dict(variables)
        current_variables["after"] = cursor
        data = graphql_request(token, query, current_variables)

        value = data
        for key in connection_path:
            value = value.get(key) if isinstance(value, dict) else None

        if not isinstance(value, dict):
            path = ".".join(connection_path)
            raise DiscussionMapError(
                f"GitHub API response does not contain connection {path}."
            )

        nodes = value.get("nodes")
        page_info = value.get("pageInfo")
        if not isinstance(nodes, list) or not isinstance(page_info, dict):
            raise DiscussionMapError(
                "GitHub API returned an invalid paginated connection."
            )

        for node in nodes:
            if not isinstance(node, dict):
                raise DiscussionMapError(
                    "GitHub API returned an invalid item in a paginated connection."
                )
            yield node

        has_next_page = page_info.get("hasNextPage")
        if not isinstance(has_next_page, bool):
            raise DiscussionMapError(
                "GitHub API returned invalid pagination information."
            )
        if not has_next_page:
            break

        next_cursor = page_info.get("endCursor")
        if not next_cursor or next_cursor == cursor:
            raise DiscussionMapError(
                "GitHub returned an invalid pagination cursor."
            )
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
        token,
        query,
        {"owner": OWNER, "repo": REPOSITORY},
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
        token,
        query,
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
        token,
        query,
        {"id": comment_node_id},
        ("node", "replies"),
    )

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
    data = graphql_request(
        token,
        query,
        {"owner": OWNER, "repo": REPOSITORY, "number": number},
    )
    repository = data.get("repository")
    discussion = (
        repository.get("discussion")
        if isinstance(repository, dict)
        else None
    )
    if not isinstance(discussion, dict):
        raise DiscussionMapError(
            f"Discussion #{number} was not found or is not accessible."
        )
    return discussion
