#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  dep_publish_comment.py
@about   Самостоятельный модуль публикации подготовленного комментария GitHub Discussion.
@purpose Проверяет манифест подготовленного файла, публикует изменение комментария и переносит файл в published.
@author  EastLab
@version 1.0.0
"""

import base64
import json
import os
import re
import sys
from datetime import date, datetime
from zoneinfo import ZoneInfo
from urllib.parse import quote

import requests
import de_github_api

OWNER = "eaststandart"
SITE_REPOSITORY = "eaststandart.github.io"
SOURCE_REPOSITORY = "eastlab-discussions-editor"
BRANCH = "main"
GRAPHQL_URL = "https://api.github.com/graphql"
SOURCE_API = f"https://api.github.com/repos/{OWNER}/{SOURCE_REPOSITORY}"
MANIFEST_RE = re.compile(r"^discussion-(\d+)-(\d+)-([A-Za-z0-9-]+)\.md$")
TIMEOUT = 30


class PublishError(Exception):
    """Ошибка публикации подготовленного комментария."""


def api_request(method, url, token, **kwargs):
    headers = kwargs.pop("headers", {})
    headers.update({
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "EastLab-Discussions-Editor",
    })
    try:
        response = de_github_api.request(
            method, url, token, headers=headers, check_status=False, **kwargs
        )
    except requests.RequestException as error:
        raise PublishError(f"Ошибка GitHub API {method}: {error}") from error
    if response.status_code < 200 or response.status_code >= 300:
        raise PublishError(
            f"GitHub API {method} {url} вернул HTTP {response.status_code}: {response.text[:1000]}"
        )
    return response


def graphql(token, query, variables):
    try:
        response = de_github_api.graphql_response(
            token, query, variables, "EastLab-Discussions-Editor"
        )
    except requests.RequestException as error:
        raise PublishError(f"Ошибка GitHub GraphQL: {error}") from error
    try:
        payload = response.json()
    except ValueError as error:
        raise PublishError("GitHub GraphQL вернул некорректный JSON.") from error
    if not isinstance(payload, dict):
        raise PublishError("GitHub GraphQL вернул неожиданный формат ответа.")
    if payload.get("errors"):
        details = "; ".join(
            item.get("message", str(item))
            for item in payload["errors"] if isinstance(item, dict)
        )
        raise PublishError(f"Ошибка GitHub GraphQL: {details}")
    return payload.get("data") or {}


def parse_frontmatter(document):
    match = re.match(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", document, re.S)
    if not match:
        raise PublishError("В манифесте отсутствует корректный frontmatter.")
    values = {}
    for line in match.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, separator, value = line.partition(":")
        if not separator:
            raise PublishError(f"Некорректная строка frontmatter: {line}")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values, match.group(1), match.end()


def extract_section_body(document, heading):
    heading_pattern = r"(?m)^### " + re.escape(heading) + r"\s*$"
    heading_match = re.search(heading_pattern, document)
    if not heading_match:
        raise PublishError(f"В манифесте отсутствует раздел «{heading}».")
    tail = document[heading_match.end():]
    tick = chr(96)
    opening_pattern = r"(?m)^[ \t]*(" + re.escape(tick * 3) + r"+)markdown[ \t]*\r?$"
    opening = re.search(opening_pattern, tail)
    if not opening:
        raise PublishError(f"В разделе «{heading}» отсутствует Markdown-блок.")
    fence = opening.group(1)
    start = opening.end()
    if tail[start:start + 2] == "\r\n":
        start += 2
    elif tail[start:start + 1] == "\n":
        start += 1
    closing = re.search(r"(?m)^[ \t]*" + re.escape(fence) + r"[ \t]*$", tail[start:])
    if not closing:
        raise PublishError(f"В разделе «{heading}» не закрыт Markdown-блок.")
    body = tail[start:start + closing.start()]
    return body[:-2] if body.endswith("\r\n") else body[:-1] if body.endswith("\n") else body


def replace_frontmatter_value(document, key, value):
    pattern = re.compile(rf"(?m)^{re.escape(key)}\s*:.*$")
    if not pattern.search(document):
        raise PublishError(f"В frontmatter отсутствует поле {key}.")
    return pattern.sub(f"{key}: {value}", document, count=1)


def finalize_document(document):
    current = re.search(r"(?m)^### Markdown текущий\s*$", document)
    formatted = re.search(r"(?m)^### Markdown обработаный\s*$", document)
    if not current or not formatted or current.start() >= formatted.start():
        raise PublishError("Разделы подготовленного файла отсутствуют или расположены неверно.")
    return document[:current.start()] + "### Markdown текущий\n" + document[formatted.end():]


def build_view_document(published_document):
    _, _, frontmatter_end = parse_frontmatter(published_document)
    body = extract_section_body(published_document, "Markdown текущий")
    return published_document[:frontmatter_end] + "\n" + body.rstrip() + "\n"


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
            "owner": OWNER, "repo": SITE_REPOSITORY,
            "number": discussion_number, "after": cursor,
        })
        discussion = (data.get("repository") or {}).get("discussion")
        if not discussion:
            raise PublishError(f"Discussion #{discussion_number} не найдено.")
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
            raise PublishError("GitHub вернул некорректный курсор пагинации.")
        cursor = next_cursor
    raise PublishError(f"Комментарий {comment_id} не найден в Discussion #{discussion_number}.")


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
        raise PublishError("GitHub не подтвердил обновление комментария.")
    return comment


def archive_manifest(filename, output_sha, published_document, view_document, token):
    destination = f"_discussions/published/{filename}"
    ref = api_request("GET", f"{SOURCE_API}/git/ref/heads/{BRANCH}", token).json()
    parent_sha = ref["object"]["sha"]
    commit = api_request("GET", f"{SOURCE_API}/git/commits/{parent_sha}", token).json()
    base_tree = commit["tree"]["sha"]

    current = api_request(
        "GET",
        f"{SOURCE_API}/contents/_output/{quote(filename, safe='')}?ref={parent_sha}",
        token,
    ).json()
    if current.get("sha") != output_sha:
        raise PublishError("Манифест в _output изменился во время публикации; архивирование отменено.")
    existing = de_github_api.request(
        "GET",
        f"{SOURCE_API}/contents/{destination}?ref={parent_sha}",
        token,
        check_status=False,
    )
    if existing.status_code != 404:
        raise PublishError(f"Файл архива уже существует или недоступен: HTTP {existing.status_code}.")

    published_blob = api_request(
        "POST", f"{SOURCE_API}/git/blobs", token,
        json={"content": base64.b64encode(published_document.encode("utf-8")).decode("ascii"), "encoding": "base64"},
    ).json().get("sha")
    if not published_blob:
        raise PublishError("GitHub не вернул SHA архивного файла.")
    view_blob = api_request(
        "POST", f"{SOURCE_API}/git/blobs", token,
        json={"content": base64.b64encode(view_document.encode("utf-8")).decode("ascii"), "encoding": "base64"},
    ).json().get("sha")
    if not view_blob:
        raise PublishError("GitHub не вернул SHA файла просмотра.")
    tree = api_request(
        "POST", f"{SOURCE_API}/git/trees", token,
        json={"base_tree": base_tree, "tree": [
            {"path": f"_output/{filename}", "mode": "100644", "type": "blob", "sha": None},
            {"path": destination, "mode": "100644", "type": "blob", "sha": published_blob},
            {"path": f"_discussions/view/{filename}", "mode": "100644", "type": "blob", "sha": view_blob},
        ]},
    ).json().get("sha")
    if not tree:
        raise PublishError("GitHub не вернул SHA дерева архива.")
    new_commit = api_request(
        "POST", f"{SOURCE_API}/git/commits", token,
        json={"message": f"Archive published Editor discussion {filename}", "tree": tree, "parents": [parent_sha]},
    ).json().get("sha")
    if not new_commit:
        raise PublishError("GitHub не вернул SHA коммита архива.")
    api_request(
        "PATCH", f"{SOURCE_API}/git/refs/heads/{BRANCH}", token,
        json={"sha": new_commit, "force": False},
    )
    return destination


def publish_discussion_comment(filename):
    match = MANIFEST_RE.fullmatch(filename or "")
    if not match:
        raise PublishError("Имя манифеста имеет недопустимый формат.")
    discussion_number, comment_id, filename_teacher = match.groups()

    admin_token = os.environ.get("MY_ADMIN_TOKEN", "").strip()
    bot_token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not admin_token:
        raise PublishError("MY_ADMIN_TOKEN не настроен: невозможно безопасно архивировать манифест.")

    source_url = f"{SOURCE_API}/contents/_output/{quote(filename, safe='')}?ref={BRANCH}"
    try:
        source_response = de_github_api.request(
            "GET",
            source_url,
            admin_token,
            headers={"User-Agent": "EastLab-Discussions-Editor"},
            check_status=False,
        )
    except requests.RequestException as error:
        raise PublishError(f"Не удалось получить манифест из _output: {error}") from error

    if source_response.status_code == 404:
        archive_url = (
            f"{SOURCE_API}/contents/_discussions/published/"
            f"{quote(filename, safe='')}?ref={BRANCH}"
        )
        archived = de_github_api.request(
            "GET",
            archive_url,
            admin_token,
            headers={"User-Agent": "EastLab-Discussions-Editor"},
            check_status=False,
        )
        if archived.status_code == 200:
            print(f"[dep_publish_comment] Манифест {filename} уже находится в published; повторный запуск завершён без изменений.")
            return f"_discussions/published/{filename}"
        raise PublishError(
            f"Манифест {filename} отсутствует в _output и не найден в published."
        )
    if source_response.status_code != 200:
        raise PublishError(
            f"Не удалось получить манифест из _output: HTTP {source_response.status_code}."
        )
    payload = source_response.json()
    output_sha = payload.get("sha")
    try:
        raw = base64.b64decode(payload["content"])
        document = raw.decode("utf-8")
    except (KeyError, ValueError, UnicodeError) as error:
        raise PublishError(f"Не удалось декодировать манифест {filename}.") from error

    metadata, frontmatter, frontmatter_end = parse_frontmatter(document)
    teacher = metadata.get("teacher", "")
    if teacher != filename_teacher:
        raise PublishError("teacher во frontmatter не совпадает с именем файла.")
    if metadata.get("published", "").lower() != "true":
        raise PublishError("Манифест не помечен published: true.")
    if metadata.get("discussion_number") != discussion_number or metadata.get("discussion_comment") != comment_id:
        raise PublishError("Идентификаторы frontmatter не совпадают с именем файла.")
    try:
        publish_date = date.fromisoformat(metadata.get("date", ""))
    except ValueError as error:
        raise PublishError("Дата публикации имеет неверный формат.") from error
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", metadata.get("date", "")):
        raise PublishError("Дата публикации должна иметь формат YYYY-MM-DD.")
    if publish_date > datetime.now(ZoneInfo("Asia/Vladivostok")).date():
        raise PublishError("Дата публикации ещё не наступила по Владивостоку.")
    if not re.fullmatch(r"[1-9]\d*", metadata.get("timestamp", "")):
        raise PublishError("Timestamp манифеста имеет неверный формат.")

    publish_as_bot_value = metadata.get("publish_as_bot", "false").lower()
    if publish_as_bot_value not in ("true", "false"):
        raise PublishError("Поле publish_as_bot должно иметь значение true или false.")
    publish_as_bot = publish_as_bot_value == "true"
    if teacher not in ("eaststandart", "EastLab"):
        publish_as_bot = True
    if publish_as_bot:
        token = bot_token
        if not token:
            raise PublishError("GITHUB_TOKEN не настроен для публикации от бота.")
    else:
        token = admin_token

    expected_body = extract_section_body(document, "Markdown текущий")
    new_body = extract_section_body(document, "Markdown обработаный")
    current = find_comment(token, int(discussion_number), int(comment_id))
    current_body = (current.get("body") or "").replace("\r\n", "\n").replace("\r", "\n")
    expected_normalized = expected_body.replace("\r\n", "\n").replace("\r", "\n")
    new_normalized = new_body.replace("\r\n", "\n").replace("\r", "\n")

    if current_body == expected_normalized:
        update_comment(token, current["id"], new_body)
        print(f"[dep_publish_comment] Обновлён комментарий #{discussion_number}/{comment_id}.")
    elif current_body == new_normalized:
        print(f"[dep_publish_comment] Комментарий #{discussion_number}/{comment_id} уже обновлён; повторное изменение пропущено.")
    else:
        raise PublishError("Текст комментария изменился после подготовки; публикация отменена.")

    published_document = finalize_document(document)
    actual_publish_date = datetime.now(ZoneInfo("Asia/Vladivostok")).date().isoformat()
    published_document = replace_frontmatter_value(
        published_document, "date", actual_publish_date
    )
    view_document = build_view_document(published_document)
    archive_path = archive_manifest(
        filename, output_sha, published_document, view_document, admin_token
    )
    print(f"[dep_publish_comment] Манифест перемещён в {archive_path}.")
    return archive_path


def main():
    try:
        payload = json.loads(os.environ.get("REQUEST_PAYLOAD", "{}"))
    except json.JSONDecodeError as error:
        raise PublishError("REQUEST_PAYLOAD содержит некорректный JSON.") from error
    filename = payload.get("manifest_file") if isinstance(payload, dict) else None
    result = publish_discussion_comment(filename)
    print(f"[dep_publish_comment] Публикация завершена: {result}.")


if __name__ == "__main__":
    try:
        main()
    except (PublishError, OSError, ValueError, KeyError) as error:
        print(f"[dep_publish_comment] Ошибка: {error}", file=sys.stderr)
        raise SystemExit(1)
