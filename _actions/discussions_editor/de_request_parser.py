#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  de_request_parser.py
@about   Модуль получения и проверки запроса Редактора дискуссий.
@purpose Проверяет сигнал repository_dispatch и соответствующий JSON-файл в _output репозитория Редактора.
@author  EastLab
@version 1.0.0
"""

import json
import os
import re
from pathlib import Path


EDITOR_DIR = Path("_editor")
REQUEST_NAME_PATTERN = re.compile(r"^request-(\d+)\.json$")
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
    if (
        not isinstance(request_file, str)
        or not REQUEST_NAME_PATTERN.fullmatch(request_file)
    ):
        raise RequestDataError("request_file имеет недопустимое имя.")

    request = payload.get("request")
    if not isinstance(request, dict):
        raise RequestDataError("client_payload.request должен быть объектом.")

    source_path = EDITOR_DIR / "_output" / request_file
    if not source_path.is_file():
        raise RequestDataError(
            f"Запрос {request_file} не найден в _output репозитория Редактора."
        )

    try:
        stored_request = json.loads(source_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise RequestDataError(
            f"Не удалось прочитать запрос {request_file}: {error}"
        ) from error

    if stored_request != request:
        raise RequestDataError(
            "JSON из client_payload не совпадает с файлом запроса в _output."
        )

    timestamp_match = REQUEST_NAME_PATTERN.fullmatch(request_file)
    timestamp = request.get("timestamp")
    if (
        isinstance(timestamp, bool)
        or not isinstance(timestamp, int)
        or timestamp != int(timestamp_match.group(1))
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

    return {
        "request_file": request_file,
        "request": request,
        "group": group,
        "mode": mode,
        "parameters": parameters,
    }
