#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  discussion_editor_pipeline.py
@about   Управляющий модуль конвейера Редактора дискуссий на стороне сайта.
@purpose Координирует получение JSON-запроса, запуск подсистемы Редактора и сохранение результата для Artifact.
@author  EastLab
@version 1.0.0
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import de_request_parser
import de_result_saver


EDITOR_DIR = Path("_editor")

UTILITY_PARAMETERS = {
    "build-map": {
        "search_text": "--search-text",
        "text_mode": "--text-mode",
        "discussion_number": "--discussion-number",
    },
    "read-comment": {
        "discussion_number": "--discussion-number",
        "comment_id": "--comment-id",
    },
}


class PipelineError(Exception):
    """Ошибка выполнения конвейера Редактора дискуссий."""


def run_editor_subsystem(group, mode, parameters):
    """Передаёт запрос общему управляющему модулю в репозитории Редактора."""
    if group != "utility" or mode not in UTILITY_PARAMETERS:
        raise PipelineError(
            f"Подсистема {group}/{mode} пока не подключена. "
            "Запрос не будет удалён из _output."
        )

    allowed = UTILITY_PARAMETERS[mode]
    unknown = set(parameters) - set(allowed)
    if unknown:
        raise PipelineError(
            "Для режима переданы неизвестные параметры: "
            + ", ".join(sorted(unknown))
        )

    command = [
        sys.executable,
        "_actions/discussions_editor.py",
        "--group",
        group,
        "--mode",
        mode,
    ]
    for key, option in allowed.items():
        value = parameters.get(key)
        if value is not None:
            command.extend([option, str(value)])

    environment = os.environ.copy()
    environment["GITHUB_TOKEN"] = os.environ.get("GITHUB_TOKEN", "")

    try:
        completed = subprocess.run(
            command,
            cwd=EDITOR_DIR,
            env=environment,
            check=True,
            capture_output=True,
            text=True,
        )
    except subprocess.CalledProcessError as error:
        details = error.stderr.strip() or error.stdout.strip()
        raise PipelineError(
            f"Операция Редактора {mode} завершилась ошибкой: {details}"
        ) from error

    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError as error:
        raise PipelineError(
            "Управляющий модуль Редактора вернул некорректный JSON."
        ) from error

    return result


def run_pipeline():
    """Выполняет конвейер до этапа сохранения Artifact; очистка вынесена отдельно."""
    request_data = de_request_parser.collect_request()
    print(
        "[ДИСПЕТЧЕР] Получен запрос: группа=%s, режим=%s, файл=%s."
        % (
            request_data["group"],
            request_data["mode"],
            request_data["request_file"],
        )
    )

    result = run_editor_subsystem(
        request_data["group"],
        request_data["mode"],
        request_data["parameters"],
    )
    saved = de_result_saver.save_result(
        request_data["mode"],
        request_data["parameters"],
        result,
        EDITOR_DIR,
    )

    output_path = os.environ.get("GITHUB_OUTPUT")
    if output_path:
        with open(output_path, "a", encoding="utf-8") as output:
            output.write(f"request_file={request_data['request_file']}\n")
            output.write(f"result_path={saved['destination']}\n")

    print(
        "[ДИСПЕТЧЕР] Конвейер обработки завершён. "
        "Artifact: %s. Запрос пока остаётся в _output."
        % saved["artifact_name"]
    )


if __name__ == "__main__":
    try:
        run_pipeline()
    except (
        de_request_parser.RequestDataError,
        de_result_saver.ResultSaveError,
        PipelineError,
    ) as error:
        print(f"Discussion Editor pipeline error: {error}", file=sys.stderr)
        raise SystemExit(1)
