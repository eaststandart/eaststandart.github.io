#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  de_result_saver.py
@about   Модуль сохранения результатов подсистем Редактора.
@purpose Проверяет результат управляющего модуля, сохраняет его в _discussions и подготавливает GitHub Actions Artifact.
@author  EastLab
@version 1.2.0
"""

import logging
import os
import re
from pathlib import Path


RESULT_FILES = {
    "build-map": ("utility", "discussion-map.md"),
    "read-comment": ("utility", "discussion-comment.md"),
    "preview": ("replacer", "replacer-report.md"),
    "replace": ("replacer", "replacer-report.md"),
}

logger = logging.getLogger(__name__)


class ResultSaveError(Exception):
    """Ошибка проверки или сохранения результата."""


def _positive_integer(value, name):
    if isinstance(value, bool) or not re.fullmatch(r"\d+", str(value)):
        raise ResultSaveError(f"Для результата нужен корректный {name}.")
    number = int(value)
    if number < 1:
        raise ResultSaveError(f"Для результата нужен положительный {name}.")
    return number


def save_result(mode, parameters, result, editor_dir, request_timestamp=None):
    """Сохраняет подтверждённый результат и передаёт параметры Artifact workflow."""
    logger.info("Проверка результата режима %s.", mode)
    if mode not in RESULT_FILES:
        raise ResultSaveError(
            f"Для режима {mode!r} не настроено сохранение результата."
        )
    if not isinstance(result, dict) or result.get("mode") != mode:
        raise ResultSaveError("Управляющий модуль вернул неожиданный результат.")

    group, expected_filename = RESULT_FILES[mode]
    if result.get("filename") != expected_filename:
        raise ResultSaveError(
            f"Для режима {mode} получено неожиданное имя файла результата."
        )

    content = result.get("content")
    if not isinstance(content, str):
        raise ResultSaveError("Содержимое результата должно быть Markdown-текстом.")

    timestamp = _positive_integer(request_timestamp, "timestamp JSON-запроса")
    identifiers = []

    discussion_number = parameters.get("discussion_number")
    comment_id = parameters.get("comment_id")

    if mode == "read-comment":
        if discussion_number is None or comment_id is None:
            raise ResultSaveError(
                "Для результата read-comment нужны discussion_number и comment_id."
            )
        identifiers = [
            str(_positive_integer(discussion_number, "discussion_number")),
            str(_positive_integer(comment_id, "comment_id")),
        ]
    elif group == "replacer":
        if comment_id is not None and discussion_number is None:
            raise ResultSaveError(
                "Для результата Replacer нельзя указывать comment_id без discussion_number."
            )
        if discussion_number is not None:
            identifiers.append(
                str(_positive_integer(discussion_number, "discussion_number"))
            )
        if comment_id is not None:
            identifiers.append(
                str(_positive_integer(comment_id, "comment_id"))
            )
    elif mode == "build-map" and discussion_number is not None:
        identifiers.append(
            str(_positive_integer(discussion_number, "discussion_number"))
        )

    artifact_name = "-".join(
        [group, mode, *identifiers, str(timestamp)]
    )
    destination_relative = f"_discussions/{group}/{artifact_name}.md"
    destination = Path(editor_dir) / destination_relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(content, encoding="utf-8")
    logger.info(
        "Результат сохранён: %s; размер=%d символов.",
        destination_relative,
        len(content),
    )

    output_path = os.environ.get("GITHUB_OUTPUT")
    if output_path:
        with open(output_path, "a", encoding="utf-8") as output:
            output.write(f"artifact_name={artifact_name}\n")
            output.write(f"artifact_path={destination.as_posix()}\n")
        logger.info("Параметры GitHub Actions Artifact подготовлены: %s.", artifact_name)

    return {
        "artifact_name": artifact_name,
        "artifact_path": destination.as_posix(),
        "destination": destination_relative,
    }
