#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  de_github_api.py
@about   Единый модуль доступа к GitHub REST и GraphQL API.
@purpose Выполняет запросы к GitHub API и повторяет только безопасные запросы при временных ошибках.
@author  EastLab
@version 1.0.0
"""

import re
import sys
import time

import requests


GRAPHQL_URL = "https://api.github.com/graphql"
REQUEST_TIMEOUT = 30
RETRY_DELAYS_SECONDS = (5, 15, 30)
MAX_ATTEMPTS = len(RETRY_DELAYS_SECONDS) + 1
RETRYABLE_STATUS_CODES = {429}


def _is_retryable_response(response):
    status = response.status_code
    return (
        status in RETRYABLE_STATUS_CODES
        or 500 <= status <= 599
        or (
            status == 403
            and response.headers.get("X-RateLimit-Remaining") == "0"
        )
    )


def request(method, url, token=None, *, retry_safe=None, **kwargs):
    """
    Выполняет REST-запрос. Повторы разрешены только для безопасных запросов.
    По умолчанию безопасным считается только GET.
    """
    method = method.upper()
    if retry_safe is None:
        retry_safe = method == "GET"

    check_status = kwargs.pop("check_status", True)
    headers = dict(kwargs.pop("headers", {}) or {})
    if token:
        headers["Authorization"] = f"Bearer {token}"
    headers.setdefault("Accept", "application/vnd.github+json")
    headers.setdefault("X-GitHub-Api-Version", "2022-11-28")
    headers.setdefault("User-Agent", "EastLab-Discussions-Editor")

    timeout = kwargs.pop("timeout", REQUEST_TIMEOUT)
    attempts = MAX_ATTEMPTS if retry_safe else 1
    for attempt in range(attempts):
        try:
            response = requests.request(
                method,
                url,
                headers=headers,
                timeout=timeout,
                **kwargs,
            )
        except requests.RequestException as error:
            if attempt >= attempts - 1:
                raise
            delay = RETRY_DELAYS_SECONDS[attempt]
            print(
                f"[de_github_api] Временная сетевая ошибка {method} {url}: "
                f"{error}. Повтор {attempt + 2}/{attempts} через {delay} сек.",
                file=sys.stderr,
            )
            time.sleep(delay)
            continue

        if retry_safe and _is_retryable_response(response):
            if attempt >= attempts - 1:
                if check_status:
                    response.raise_for_status()
                return response
            delay = RETRY_DELAYS_SECONDS[attempt]
            print(
                f"[de_github_api] GitHub API вернул HTTP "
                f"{response.status_code} для {method} {url}. "
                f"Повтор {attempt + 2}/{attempts} через {delay} сек.",
                file=sys.stderr,
            )
            response.close()
            time.sleep(delay)
            continue

        if check_status:
            response.raise_for_status()
        return response

    raise requests.RequestException("Не удалось выполнить запрос к GitHub API.")


def graphql_response(token, query, variables, user_agent):
    """
    Выполняет GraphQL-запрос. Query можно повторять; Mutation выполняется один раз.
    """
    operation_match = re.search(
        r"\b(query|mutation|subscription)\b",
        re.sub(r"#[^\n]*", "", query),
        re.IGNORECASE,
    )
    operation = operation_match.group(1).lower() if operation_match else "unknown"
    retry_safe = operation == "query"

    return request(
        "POST",
        GRAPHQL_URL,
        token,
        retry_safe=retry_safe,
        json={"query": query, "variables": variables},
        headers={
            "Content-Type": "application/json",
            "User-Agent": user_agent,
        },
    )
