#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  de_result_saver.py
@about   Модуль сохранения результатов подсистем Редактора.
@purpose Проверяет результат управляющего модуля, сохраняет его в _discussions и подготавливает GitHub Actions Artifact.
@author  EastLab
@version 1.2.0
"""

import json
import logging
import os
import re
from datetime import datetime, timezone
from pathlib import Path


RESULT_FILES = {
    ("replacer", "mapper"): "discussion-map.md",
    ("editor", "read-comment"): "discussion-comment.md",
    ("replacer", "preview"): "replacer-report.md",
    ("replacer", "replace"): "replacer-report.md",
    ("editor", "format"): "editor-format-report.md",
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


def save_result(group, mode, parameters, result, editor_dir, request_timestamp, teacher):
    """Сохраняет подтверждённый результат и передаёт параметры Artifact workflow."""
    logger.info("Проверка результата режима %s.", mode)
    result_key = (group, mode)
    if result_key not in RESULT_FILES:
        raise ResultSaveError(
            f"Для режима {group}/{mode} не настроено сохранение результата."
        )
    if not isinstance(result, dict) or result.get("mode") != mode:
        raise ResultSaveError("Управляющий модуль вернул неожиданный результат.")

    expected_filename = RESULT_FILES[result_key]
    if result.get("filename") != expected_filename:
        raise ResultSaveError(
            f"Для режима {mode} получено неожиданное имя файла результата."
        )

    content = result.get("content")
    if not isinstance(content, str):
        raise ResultSaveError("Содержимое результата должно быть Markdown-текстом.")

    prepared_files = result.get("prepared_files", {})
    prepared_file_shas = result.get("prepared_file_shas", {})
    if mode == "format":
        if not isinstance(prepared_files, dict):
            raise ResultSaveError("prepared_files должен быть словарём имён и Markdown-содержимого.")
        if not isinstance(prepared_file_shas, dict) or set(prepared_file_shas) != set(prepared_files):
            raise ResultSaveError("prepared_file_shas должен содержать SHA для каждого подготовленного файла.")
    elif prepared_files or prepared_file_shas:
        raise ResultSaveError("Подготовленные файлы допускаются только для режима format.")

    timestamp = _positive_integer(request_timestamp, "timestamp JSON-запроса")
    if not isinstance(teacher, str) or not re.fullmatch(r"[A-Za-z0-9-]+", teacher):
        raise ResultSaveError("Для результата нужен корректный teacher.")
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
        report_date = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        content = (
            "---\n"
            "repo: eaststandart.github.io\n"
            f"discussion_number: {identifiers[0]}\n"
            f"discussion_comment: {identifiers[1]}\n"
            f"data: {report_date}\n"
            'title: "Отчет: чтение комментария"\n'
            f'resource: "https://github.com/eaststandart/eaststandart.github.io/discussions/{identifiers[0]}#discussioncomment-{identifiers[1]}"\n'
            "---\n\n"
            f"{content}"
        )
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
    elif mode == "mapper" and discussion_number is not None:
        identifiers.append(
            str(_positive_integer(discussion_number, "discussion_number"))
        )
    elif mode == "format":
        if comment_id not in (None, "") and discussion_number in (None, ""):
            raise ResultSaveError("Для результата format нельзя указывать comment_id без discussion_number.")
        if parameters.get("scope", "targets") == "custom":
            if discussion_number not in (None, ""):
                identifiers.append(str(_positive_integer(discussion_number, "discussion_number")))
            if comment_id not in (None, ""):
                identifiers.append(str(_positive_integer(comment_id, "comment_id")))

    artifact_name = "-".join(
        [group, mode, *identifiers, str(timestamp), teacher]
    )
    destination_relative = f"_discussions/report/{artifact_name}.md"
    destination = Path(editor_dir) / destination_relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(content, encoding="utf-8")

    if mode == "format":
        staging_dir = Path(editor_dir) / "prepublish"
        if staging_dir.exists():
            for old_file in staging_dir.glob("*.md"):
                old_file.unlink()
        staging_dir.mkdir(parents=True, exist_ok=True)
        for filename, file_content in prepared_files.items():
            if not re.fullmatch(rf"discussion-\d+-\d+-{re.escape(teacher)}\.md", filename):
                raise ResultSaveError(f"Недопустимое имя подготовленного файла: {filename}.")
            if not isinstance(file_content, str):
                raise ResultSaveError(f"Содержимое {filename} должно быть текстом.")
            expected_sha = prepared_file_shas[filename]
            if expected_sha is not None and not re.fullmatch(r"[0-9a-f]{40}", str(expected_sha)):
                raise ResultSaveError(f"Некорректный исходный SHA для {filename}.")
            (staging_dir / filename).write_text(file_content, encoding="utf-8")
        manifest_path = Path(editor_dir) / f"prepublish-manifest-{teacher}.json"
        manifest_path.write_text(
            json.dumps(prepared_file_shas, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        logger.info("Подготовлено файлов для атомарного сохранения: %d.", len(prepared_files))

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
