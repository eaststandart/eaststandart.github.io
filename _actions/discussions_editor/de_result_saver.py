#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  de_result_saver.py
@about   Модуль сохранения результатов Utility.
@purpose Проверяет результат управляющего модуля Редактора, сохраняет его в _data и подготавливает GitHub Actions Artifact.
@author  EastLab
@version 1.0.0
"""

import json
import os
from pathlib import Path


RESULT_FILES = {
    "build-map": ("discussion-map.md", "_data/discussion-map.md"),
    "read-comment": ("discussion-comment.md", "_data/discussion-comment.md"),
}


class ResultSaveError(Exception):
    """Ошибка проверки или сохранения результата."""


def save_result(mode, parameters, result, editor_dir):
    """Сохраняет подтверждённый результат и передаёт параметры Artifact workflow."""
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
                "Для Artifact результата read-comment нужны discussion_number и comment_id."
            )
        artifact_name = f"discussion-comment-{discussion_number}-{comment_id}"
    else:
        artifact_name = "discussion-occurrence-map"

    destination = Path(editor_dir) / destination_relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(content, encoding="utf-8")

    output_path = os.environ.get("GITHUB_OUTPUT")
    if output_path:
        with open(output_path, "a", encoding="utf-8") as output:
            output.write(f"artifact_name={artifact_name}\n")
            output.write(f"artifact_path={destination.as_posix()}\n")

    print(f"Результат сохранён: {destination_relative}.")
    return {
        "artifact_name": artifact_name,
        "artifact_path": destination.as_posix(),
        "destination": destination_relative,
    }
