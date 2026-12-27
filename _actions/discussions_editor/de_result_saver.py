#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  de_result_saver.py
@about   Модуль сохранения результатов Utility.
@purpose Проверяет результат управляющего модуля Редактора, сохраняет его в _data и подготавливает GitHub Actions Artifact.
@author  EastLab
@version 1.1.0
"""

import logging
import os
import re
from pathlib import Path


RESULT_FILES = {
    "build-map": ("discussion-map.md", "_data/discussion-map.md"),
    "read-comment": ("discussion-comment.md", None),
}

logger = logging.getLogger(__name__)


class ResultSaveError(Exception):
    """Ошибка проверки или сохранения результата."""


def save_result(mode, parameters, result, editor_dir, request_timestamp=None):
    """Сохраняет подтверждённый результат и передаёт параметры Artifact workflow."""
    logger.info("Проверка результата режима %s.", mode)
    if mode not in RESULT_FILES:
        raise ResultSaveError(
            f"Для режима {mode!r} не настроено сохранение результата."
        )
    if not isinstance(result, dict) or result.get("mode") != mode:
        raise ResultSaveError("Управляющий модуль вернул неожиданный результат.")

    expected_filename, destination_relative = RESULT_FILES[mode]
    if result.get("filename") != expected_filename:
        raise ResultSaveError(
            f"Для режима {mode} получено неожиданное имя файла результата."
        )

    content = result.get("content")
    if not isinstance(content, str):
        raise ResultSaveError("Содержимое результата должно быть Markdown-текстом.")

    if mode == "read-comment":
        discussion_number = parameters.get("discussion_number")
        comment_id = parameters.get("comment_id")
        if discussion_number is None or comment_id is None:
            raise ResultSaveError(
                "Для результата read-comment нужны discussion_number и comment_id."
            )
        if (
            not re.fullmatch(r"\d+", str(discussion_number))
            or not re.fullmatch(r"\d+", str(comment_id))
        ):
            raise ResultSaveError(
                "Для результата read-comment нужны числовые discussion_number и comment_id."
            )
        if (
            isinstance(request_timestamp, bool)
            or not isinstance(request_timestamp, int)
            or request_timestamp < 1
        ):
            raise ResultSaveError(
                "Для результата read-comment нужен корректный timestamp JSON-запроса."
            )
        artifact_name = (
            f"discussion-comment-{discussion_number}-{comment_id}-{request_timestamp}"
        )
        destination_relative = f"_data/{artifact_name}.md"
    else:
        artifact_name = "discussion-occurrence-map"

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
