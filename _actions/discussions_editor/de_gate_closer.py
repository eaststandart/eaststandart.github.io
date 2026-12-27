#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  de_gate_closer.py
@about   Модуль закрытия шлюза запросов Редактора дискуссий.
@purpose После успешной обработки и загрузки Artifact атомарно сохраняет результат и удаляет обработанный JSON-запрос из _output через GitHub Git Database API.
@author  EastLab
@version 1.1.0
"""

import base64
import json
import logging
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
REQUEST_NAME_PATTERN = re.compile(
    r"^request-(replacer|utility|editor)-(preview|replace|build-map|read-comment|format|publish)-"
    r"(?:(\d+)-)?(?:(\d+)-)?(\d+)-([A-Za-z0-9-]+)\.json$"
)
SHA_PATTERN = re.compile(r"^[0-9a-f]{40}$")
RESULT_PATH_PATTERN = re.compile(
    r"^_discussions/(?:utility/utility-build-map(?:-\d+)?|utility/utility-read-comment-\d+-\d+|"
    r"replacer/replacer-(?:preview|replace)(?:-\d+){0,2}|"
    r"editor/editor-format(?:-\d+){0,2})-\d+-[A-Za-z0-9-]+\.md$"
)
REQUEST_TIMEOUT = 30
logger = logging.getLogger(__name__)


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


def close_gate(
    request_file,
    request_sha,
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
    request_match = REQUEST_NAME_PATTERN.fullmatch(request_file)
    request_teacher = request_match.group(6)
    if not isinstance(result_path, str) or not RESULT_PATH_PATTERN.fullmatch(result_path) or not result_path.endswith(f"-{request_teacher}.md"):
        raise GateCloserError("Путь результата не содержит teacher из имени запроса.")
    if not isinstance(request_sha, str) or not SHA_PATTERN.fullmatch(request_sha):
        raise GateCloserError("SHA обработанного запроса имеет недопустимый формат.")
    if (
        not isinstance(result_path, str)
        or not RESULT_PATH_PATTERN.fullmatch(result_path)
    ):
        raise GateCloserError("Недопустимый путь результата для сохранения.")

    local_result = EDITOR_DIR / result_path
    if not local_result.is_file():
        raise GateCloserError(
            f"Результат {result_path} отсутствует в рабочем каталоге."
        )

    token = os.environ.get("MY_ADMIN_TOKEN", "").strip()
    if not token:
        raise GateCloserError("Токен MY_ADMIN_TOKEN не найден. Очистка отменена.")

    logger.info("Подготовка закрытия запроса %s.", request_file)
    logger.info("Результат для сохранения: %s.", result_path)
    result_content = local_result.read_bytes()
    logger.info("Локальный результат получен: %d байт.", len(result_content))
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
        logger.info("Текущий commit ветки %s: %s.", BRANCH, parent_sha)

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
        if actual_request_sha != request_sha:
            raise GateCloserError(
                "SHA запроса в удалённом _output не совпадает с SHA, "
                "полученным при обработке. Возможно, запрос изменился; "
                "очистка отменена."
            )

        logger.info("SHA запроса подтверждён: %s.", request_file)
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
        logger.info("Blob результата создан: %s.", result_blob_sha)
        if not result_blob_sha:
            raise GateCloserError("GitHub не вернул SHA сохранённого результата.")

        tree_entries = [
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
        ]

        if request_match.group(2) == "format":
            staging_dir = EDITOR_DIR / "prepublish"
            prepared_files = sorted(staging_dir.glob("discussion-*.md"))
            manifest_path = EDITOR_DIR / "prepublish-manifest.json"
            if not manifest_path.is_file():
                raise GateCloserError("Не найден манифест SHA подготовленных файлов.")
            try:
                expected_shas = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError) as error:
                raise GateCloserError(f"Не удалось прочитать манифест SHA: {error}") from error
            if not isinstance(expected_shas, dict) or set(expected_shas) != {
                item.name for item in prepared_files
            }:
                raise GateCloserError("Состав манифеста SHA не совпадает с подготовленными файлами.")

            for prepared_file in prepared_files:
                if not re.fullmatch(rf"discussion-\d+-\d+-{re.escape(request_teacher)}\.md", prepared_file.name):
                    raise GateCloserError(
                        f"Недопустимое имя подготовленного файла: {prepared_file.name}."
                    )
                expected_sha = expected_shas[prepared_file.name]
                if expected_sha is not None and not re.fullmatch(r"[0-9a-f]{40}", str(expected_sha)):
                    raise GateCloserError(f"Некорректный исходный SHA файла {prepared_file.name}.")

                current_url = (
                    f"{API_BASE}/contents/_discussions/editor/prepublish/"
                    f"{quote(prepared_file.name, safe='')}?ref={parent_sha}"
                )
                try:
                    current_response = session.get(current_url, timeout=REQUEST_TIMEOUT)
                except requests.RequestException as error:
                    raise GateCloserError(
                        f"Не удалось проверить актуальность {prepared_file.name}: {error}"
                    ) from error

                if expected_sha is None:
                    if current_response.status_code != 404:
                        raise GateCloserError(
                            f"Файл {prepared_file.name} появился в исходном репозитории во время обработки; "
                            "сохранение отменено во избежание перезаписи."
                        )
                elif (
                    current_response.status_code != 200
                    or current_response.json().get("sha") != expected_sha
                ):
                    raise GateCloserError(
                        f"Файл {prepared_file.name} изменился в исходном репозитории во время обработки; "
                        "сохранение отменено, ручные изменения сохранены."
                    )

                prepared_blob = _request(
                    session,
                    "POST",
                    f"{API_BASE}/git/blobs",
                    json={
                        "content": base64.b64encode(prepared_file.read_bytes()).decode("ascii"),
                        "encoding": "base64",
                    },
                ).json().get("sha")
                if not prepared_blob:
                    raise GateCloserError(
                        f"GitHub не вернул SHA файла {prepared_file.name}."
                    )
                tree_entries.append({
                    "path": f"_discussions/editor/prepublish/{prepared_file.name}",
                    "mode": "100644",
                    "type": "blob",
                    "sha": prepared_blob,
                })
            logger.info(
                "Подготовленные файлы для записи в исходный репозиторий: %d.",
                len(prepared_files),
            )

        tree_response = _request(
            session,
            "POST",
            f"{API_BASE}/git/trees",
            json={
                "base_tree": base_tree_sha,
                "tree": tree_entries,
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
                "message": f"Complete Discussions Editor {request_file}",
                "tree": new_tree_sha,
                "parents": [parent_sha],
            },
        )
        new_commit_sha = new_commit_response.json().get("sha")
        if not new_commit_sha:
            raise GateCloserError("GitHub не вернул SHA завершающего коммита.")

        logger.info("Создан commit завершения запроса: %s.", new_commit_sha)
        _request(
            session,
            "PATCH",
            f"{API_BASE}/git/refs/heads/{BRANCH}",
            json={"sha": new_commit_sha, "force": False},
        )

    logger.info(
        "Запрос %s завершён. Результат сохранён в %s; файл удалён из _output.",
        request_file,
        result_path,
    )


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="[%(name)s] %(message)s",
        stream=sys.stdout,
        force=True,
    )
    request_file = os.environ.get("REQUEST_FILE", "").strip()
    request_sha = os.environ.get("REQUEST_SHA", "").strip()
    result_path = os.environ.get("RESULT_PATH", "").strip()
    close_gate(
        request_file,
        request_sha,
        result_path,
        processing_confirmed=True,
    )


if __name__ == "__main__":
    try:
        main()
    except (GateCloserError, OSError, ValueError, KeyError):
        logger.exception(
            "Закрытие шлюза запроса завершилось с ошибкой."
        )
        raise SystemExit(1)
