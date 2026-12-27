#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  de_request_parser.py
@about   Модуль получения и проверки запроса Редактора дискуссий.
@purpose Получает JSON-запрос из _output репозитория Редактора через GitHub REST API и сверяет его с сигналом repository_dispatch.
@author  EastLab
@version 1.1.0
"""

import base64
import json
import logging
import os
import re
from urllib.parse import quote

import requests


OWNER = "eaststandart"
REPOSITORY = "eastlab-discussions-editor"
BRANCH = "main"
API_BASE = f"https://api.github.com/repos/{OWNER}/{REPOSITORY}"
REQUEST_NAME_PATTERN = re.compile(r"^request-(?:(\d+)-(\d+)-|build-map-)?(\d+)\.json$")
REQUEST_TIMEOUT = 30
logger = logging.getLogger(__name__)
MODE_GROUPS = {
    "preview": "replacer",
    "replace": "replacer",
    "build-map": "utility",
    "read-comment": "utility",
    "format": "editor",
    "publish": "editor",
}


class RequestDataError(Exception):
    """Ошибка получения или проверки JSON-запроса."""


def _fetch_request_file(token, request_file):
    """Получает один JSON-файл из _output через GitHub Contents API."""
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "EastLab-Discussions-Editor",
    }
    url = (
        f"{API_BASE}/contents/_output/{quote(request_file, safe='')}"
        f"?ref={BRANCH}"
    )
    logger.info("Получение файла запроса из %s/%s: %s.", OWNER, REPOSITORY, request_file)
    try:
        response = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT)
    except requests.RequestException as error:
        raise RequestDataError(
            f"Не удалось получить запрос из GitHub API: {error}"
        ) from error

    if response.status_code != 200:
        raise RequestDataError(
            f"GitHub API не смог получить {request_file}: "
            f"HTTP {response.status_code}: {response.text[:500]}"
        )

    try:
        payload = response.json()
        encoded_content = payload.get("content")
        request_sha = payload.get("sha")
        if not isinstance(encoded_content, str) or not isinstance(request_sha, str):
            raise ValueError("Отсутствует content или sha.")
        raw_content = base64.b64decode(encoded_content)
        stored_request = json.loads(raw_content.decode("utf-8"))
    except (ValueError, UnicodeError, json.JSONDecodeError) as error:
        raise RequestDataError(
            f"Не удалось разобрать файл запроса {request_file}: {error}"
        ) from error

    if not isinstance(stored_request, dict):
        raise RequestDataError(
            f"Файл запроса {request_file} должен содержать JSON-объект."
        )

    logger.info("Файл запроса получен: %s; SHA=%s.", request_file, request_sha)
    return stored_request, request_sha


def collect_request():
    """Получает запрос из client_payload и сверяет его с файлом в _output."""
    raw_payload = os.environ.get("REQUEST_PAYLOAD", "")
    try:
        payload = json.loads(raw_payload)
    except json.JSONDecodeError as error:
        raise RequestDataError(
            "repository_dispatch client_payload не является корректным JSON."
        ) from error

    if not isinstance(payload, dict):
        raise RequestDataError("client_payload должен быть JSON-объектом.")

    request_file = payload.get("request_file")
    logger.info("Сигнал repository_dispatch получен. Проверяю файл запроса.")
    if (
        not isinstance(request_file, str)
        or not REQUEST_NAME_PATTERN.fullmatch(request_file)
    ):
        raise RequestDataError("request_file имеет недопустимое имя.")

    request = payload.get("request")
    if not isinstance(request, dict):
        raise RequestDataError("client_payload.request должен быть объектом.")

    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        raise RequestDataError("GITHUB_TOKEN не найден. Получение запроса отменено.")

    stored_request, request_sha = _fetch_request_file(token, request_file)
    if stored_request != request:
        raise RequestDataError(
            "JSON из client_payload не совпадает с файлом запроса в _output."
        )

    logger.info("Содержимое client_payload совпадает с файлом %s.", request_file)

    timestamp_match = REQUEST_NAME_PATTERN.fullmatch(request_file)
    timestamp = request.get("timestamp")
    if (
        isinstance(timestamp, bool)
        or not isinstance(timestamp, int)
        or timestamp != int(timestamp_match.group(3))
    ):
        raise RequestDataError(
            "Timestamp запроса не совпадает с именем файла."
        )

    teacher = request.get("teacher")
    if not isinstance(teacher, str) or not teacher.strip():
        raise RequestDataError("В запросе отсутствует корректный teacher.")

    group = request.get("group")
    mode = request.get("mode")
    if not isinstance(group, str) or not isinstance(mode, str):
        raise RequestDataError("Запрос должен содержать group и mode.")
    if MODE_GROUPS.get(mode) != group:
        raise RequestDataError(
            f"Режим {mode!r} не относится к группе {group!r}."
        )

    parameters = request.get("parameters", {})
    if not isinstance(parameters, dict):
        raise RequestDataError("parameters должен быть JSON-объектом.")
    filename_discussion = timestamp_match.group(1)
    filename_comment = timestamp_match.group(2)
    filename_is_build_map = request_file.startswith("request-build-map-")
    if mode == "build-map":
        if not filename_is_build_map:
            raise RequestDataError(
                "Имя файла build-map должно иметь формат request-build-map-{timestamp}.json."
            )
    elif filename_is_build_map:
        raise RequestDataError(
            "Формат request-build-map-{timestamp}.json допустим только для режима build-map."
        )
    if mode == "read-comment":
        if filename_discussion is None or filename_comment is None:
            raise RequestDataError(
                "Имя файла read-comment должно содержать номер Discussion и ID комментария."
            )
        if (
            str(parameters.get("discussion_number")) != filename_discussion
            or str(parameters.get("comment_id")) != filename_comment
        ):
            raise RequestDataError(
                "Идентификаторы в имени файла не совпадают с параметрами JSON-запроса."
            )
    elif filename_discussion is not None or filename_comment is not None:
        raise RequestDataError(
            "Идентификаторы Discussion и комментария в имени файла допустимы только для read-comment."
        )

    logger.info(
        "Параметры запроса проверены: teacher=%s, группа=%s, режим=%s, timestamp=%s.",
        teacher,
        group,
        mode,
        timestamp,
    )

    return {
        "request_file": request_file,
        "request_sha": request_sha,
        "request": request,
        "group": group,
        "mode": mode,
        "parameters": parameters,
    }
