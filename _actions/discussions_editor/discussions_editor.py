#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  discussions_editor.py
@about   Модуль диспетчера обработки запросов Редактора дискуссий на стороне сайта.
@purpose Получает JSON-запрос из отдельного репозитория через GitHub REST API, запускает соответствующую подсистему Редактора и сохраняет результат для GitHub Actions Artifact.
@author  EastLab
@version 1.2.0
"""

import json
import logging
import os
import subprocess
import sys
from pathlib import Path

import de_request_parser
import de_result_saver


LOGGER_NAME = "discussions_editor"
LOG_FORMAT = "[%(name)s] %(message)s"

logger = logging.getLogger(LOGGER_NAME)

EDITOR_DIR = Path("_actions/discussions_editor")
RESULT_DIR = Path("_editor")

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

REPLACER_PARAMETERS = {
    "preview": {
        "search_text": "--search-text",
        "text_mode": "--text-mode",
        "discussion_number": "--discussion-number",
        "comment_id": "--comment-id",
    },
    "replace": {
        "search_text": "--search-text",
        "replacement_text": "--replacement-text",
        "text_mode": "--text-mode",
        "discussion_number": "--discussion-number",
        "comment_id": "--comment-id",
    },
}

EDITOR_PARAMETERS = {
    "format": {
        "scope": "--scope",
        "discussion_number": "--discussion-number",
        "comment_id": "--comment-id",
    },
}


class DispatcherError(Exception):
    """Ошибка выполнения запроса Редактора дискуссий."""


def configure_logging():
    """Настраивает единый формат сообщений диспетчера и его подсистем."""
    logging.basicConfig(
        level=logging.INFO,
        format=LOG_FORMAT,
        stream=sys.stdout,
        force=True,
    )


def run_editor_subsystem(group, mode, parameters, teacher, request_timestamp):
    """Передаёт запрос специализированной подсистеме Редактора."""
    if group == "utility" and mode in UTILITY_PARAMETERS:
        dispatcher_script = "de_utility_dispatcher.py"
        allowed = UTILITY_PARAMETERS[mode]
    elif group == "replacer" and mode == "read-comment":
        dispatcher_script = "de_utility_dispatcher.py"
        allowed = UTILITY_PARAMETERS[mode]
    elif group == "replacer" and mode in REPLACER_PARAMETERS:
        dispatcher_script = "de_replacer_dispatcher.py"
        allowed = REPLACER_PARAMETERS[mode]
    elif group == "editor" and mode in EDITOR_PARAMETERS:
        dispatcher_script = "de_editor_dispatcher.py"
        allowed = EDITOR_PARAMETERS[mode]
    else:
        raise DispatcherError(
            f"Подсистема {group}/{mode} пока не подключена. "
            "Запрос останется в _output."
        )

    unknown = set(parameters) - set(allowed)
    if unknown:
        raise DispatcherError(
            "Для режима переданы неизвестные параметры: "
            + ", ".join(sorted(unknown))
        )

    command = [
        sys.executable,
        dispatcher_script,
        "--group",
        group,
        "--mode",
        mode,
    ]
    if group == "editor":
        command.extend(["--teacher", teacher])
        if mode == "format":
            command.extend(["--timestamp", str(request_timestamp)])
    for key, option in allowed.items():
        value = parameters.get(key)
        if value is not None:
            command.extend([option, str(value)])

    environment = os.environ.copy()
    environment["GITHUB_TOKEN"] = os.environ.get("GITHUB_TOKEN", "")

    logger.info(
        "Запуск подсистемы Редактора: группа=%s, режим=%s.",
        group,
        mode,
    )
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
        raise DispatcherError(
            f"Операция {group}/{mode} завершилась с ошибкой: {details}"
        ) from error

    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError as error:
        raise DispatcherError(
            "Подсистема Редактора вернула некорректный JSON."
        ) from error

    logger.info("Подсистема Редактора завершила режим %s.", mode)
    return result


def run_dispatcher():
    """Выполняет запрос до сохранения Artifact; закрытие очереди выполняется отдельно."""
    logger.info("Запуск обработки запроса.")
    logger.info("Этап 1/3: получение и проверка JSON-запроса.")
    request_data = de_request_parser.collect_request()

    logger.info(
        "Запрос получен: группа=%s, режим=%s, файл=%s.",
        request_data["group"],
        request_data["mode"],
        request_data["request_file"],
    )

    logger.info("Этап 2/3: выполнение операции Редактора.")
    result = run_editor_subsystem(
        request_data["group"],
        request_data["mode"],
        request_data["parameters"],
        request_data["teacher"],
        request_data["request"]["timestamp"],
    )

    logger.info("Этап 3/3: проверка и сохранение результата.")
    saved = de_result_saver.save_result(
        request_data["group"],
        request_data["mode"],
        request_data["parameters"],
        result,
        RESULT_DIR,
        request_data["request"]["timestamp"],
        request_data["teacher"],
    )

    output_path = os.environ.get("GITHUB_OUTPUT")
    if output_path:
        with open(output_path, "a", encoding="utf-8") as output:
            output.write(f"request_file={request_data['request_file']}\n")
            output.write(f"request_sha={request_data['request_sha']}\n")
            output.write(f"result_path={saved['destination']}\n")
            output.write(f"artifact_name={saved['artifact_name']}\n")
            output.write(f"artifact_path={saved['artifact_path']}\n")

    logger.info(
        "Обработка запроса завершена. Artifact: %s. "
        "Запрос остаётся в _output до загрузки Artifact и закрытия шлюза.",
        saved["artifact_name"],
    )
    return saved


def main():
    configure_logging()
    try:
        run_dispatcher()
    except Exception:
        logger.exception("Обработка запроса завершилась с ошибкой.")
        return 1
    logger.info("Завершение диспетчера. Код результата: 0.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
