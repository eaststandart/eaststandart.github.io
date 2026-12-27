#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  de_gate_closer.py
@about   Модуль закрытия шлюза запросов Редактора дискуссий.
@purpose После успешной обработки и загрузки Artifact атомарно сохраняет результат и удаляет обработанный JSON-запрос из _output через GitHub Git Database API.
@author  EastLab
@version 1.0.0
"""

import base64
import hashlib
import os
import re
import sys
from pathlib import Path
from urllib.parse import quote

import requests


OWNER = "eaststandart"
REPOSITORY = "eastlab-discussions-editor"
BRANCH = "main"
EDITOR_DIR = Path("_editor")
API_BASE = f"https://api.github.com/repos/{OWNER}/{REPOSITORY}"
REQUEST_NAME_PATTERN = re.compile(r"^request-(\d+)\.json$")
RESULT_PATHS = {
    "_data/discussion-map.md",
    "_data/discussion-comment.md",
}
REQUEST_TIMEOUT = 30


class GateCloserError(Exception):
    """Ошибка безопасного завершения запроса."""


def _request(session, method, url, **kwargs):
    """Выполняет GitHub REST-запрос и проверяет HTTP-ответ."""
    try:
        response = session.request(
            method,
            url,
            timeout=REQUEST_TIMEOUT,
            **kwargs,
        )
    except requests.RequestException as error:
        raise GateCloserError(
            f"Сетевая ошибка GitHub API ({method}): {error}"
        ) from error

    if response.status_code < 200 or response.status_code >= 300:
        raise GateCloserError(
            f"GitHub API {method} {url} вернул HTTP "
            f"{response.status_code}: {response.text[:1000]}"
        )
    return response


def _git_blob_sha(content):
    """Вычисляет Git SHA-1 blob для проверки исходного запроса."""
    header = b"blob " + str(len(content)).encode("ascii") + bytes([0])
    return hashlib.sha1(header + content).hexdigest()


def close_gate(
    request_file,
    result_path,
    processing_confirmed=False,
):
    """Одним Git-коммитом сохраняет результат и удаляет только текущий запрос."""
    if processing_confirmed is not True:
        raise GateCloserError(
            "Очистка запрещена: успешная обработка и загрузка Artifact не подтверждены."
        )
    if (
        not isinstance(request_file, str)
        or not REQUEST_NAME_PATTERN.fullmatch(request_file)
    ):
        raise GateCloserError("Имя файла запроса имеет недопустимый формат.")
    if result_path not in RESULT_PATHS:
        raise GateCloserError("Недопустимый путь результата для сохранения.")

    local_request = EDITOR_DIR / "_output" / request_file
    local_result = EDITOR_DIR / result_path
    if not local_request.is_file():
        raise GateCloserError(
            f"Запрос {request_file} отсутствует в локальной копии _output."
        )
    if not local_result.is_file():
        raise GateCloserError(
            f"Результат {result_path} отсутствует в локальной копии Редактора."
        )

    token = os.environ.get("MY_ADMIN_TOKEN", "").strip()
    if not token:
        raise GateCloserError("Токен MY_ADMIN_TOKEN не найден. Очистка отменена.")

    request_content = local_request.read_bytes()
    result_content = local_result.read_bytes()
    expected_request_sha = _git_blob_sha(request_content)

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "EastLab-Discussions-Editor",
    }

    with requests.Session() as session:
        session.headers.update(headers)

        ref_response = _request(
            session,
            "GET",
            f"{API_BASE}/git/ref/heads/{BRANCH}",
        )
        parent_sha = ref_response.json()["object"]["sha"]

        commit_response = _request(
            session,
            "GET",
            f"{API_BASE}/git/commits/{parent_sha}",
        )
        base_tree_sha = commit_response.json()["tree"]["sha"]

        request_url = (
            f"{API_BASE}/contents/_output/{quote(request_file, safe='')}"
            f"?ref={parent_sha}"
        )
        request_response = _request(session, "GET", request_url)
        actual_request_sha = request_response.json().get("sha")
        if actual_request_sha != expected_request_sha:
            raise GateCloserError(
                "SHA запроса в удалённом _output не совпадает с обработанным "
                "файлом. Возможно, запрос изменился; очистка отменена."
            )

        blob_response = _request(
            session,
            "POST",
            f"{API_BASE}/git/blobs",
            json={
                "content": base64.b64encode(result_content).decode("ascii"),
                "encoding": "base64",
            },
        )
        result_blob_sha = blob_response.json().get("sha")
        if not result_blob_sha:
            raise GateCloserError("GitHub не вернул SHA сохранённого результата.")

        tree_response = _request(
            session,
            "POST",
            f"{API_BASE}/git/trees",
            json={
                "base_tree": base_tree_sha,
                "tree": [
                    {
                        "path": f"_output/{request_file}",
                        "mode": "100644",
                        "type": "blob",
                        "sha": None,
                    },
                    {
                        "path": result_path,
                        "mode": "100644",
                        "type": "blob",
                        "sha": result_blob_sha,
                    },
                ],
            },
        )
        new_tree_sha = tree_response.json().get("sha")
        if not new_tree_sha:
            raise GateCloserError("GitHub не вернул SHA нового дерева.")

        new_commit_response = _request(
            session,
            "POST",
            f"{API_BASE}/git/commits",
            json={
                "message": f"Complete Discussions Editor request {request_file}",
                "tree": new_tree_sha,
                "parents": [parent_sha],
            },
        )
        new_commit_sha = new_commit_response.json().get("sha")
        if not new_commit_sha:
            raise GateCloserError("GitHub не вернул SHA завершающего коммита.")

        _request(
            session,
            "PATCH",
            f"{API_BASE}/git/refs/heads/{BRANCH}",
            json={"sha": new_commit_sha, "force": False},
        )

    print(
        f"Запрос {request_file} завершён. "
        f"Результат сохранён в {result_path}; файл удалён из _output."
    )


def main():
    request_file = os.environ.get("REQUEST_FILE", "").strip()
    result_path = os.environ.get("RESULT_PATH", "").strip()
    close_gate(
        request_file,
        result_path,
        processing_confirmed=True,
    )


if __name__ == "__main__":
    try:
        main()
    except (GateCloserError, OSError, ValueError, KeyError) as error:
        print(f"Discussion Editor gate closer error: {error}", file=sys.stderr)
        raise SystemExit(1)
