#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  discussions_editor.py
@about   Модуль диспетчера обработки запросов Редактора дискуссий на стороне сайта.
@purpose Получает JSON-запрос из отдельного репозитория через GitHub REST API, запускает соответствующую подсистему Редактора и сохраняет результат для GitHub Actions Artifact.
@author  EastLab
@version 1.3.0
"""

import json
import logging
import os
import sys
from pathlib import Path

import de_editor_read_comment
import de_editor_format_comment
import de_replacer_preview
import de_replacer_replace
import de_request_parser
import de_result_saver
import de_utility_comment_map_builder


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
    "read-comment": {
        "discussion_number": "--discussion-number",
        "comment_id": "--comment-id",
    },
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
    """Направляет запрос непосредственно в рабочий модуль выбранной операции."""
    if group == "utility" and mode in UTILITY_PARAMETERS:
        allowed = UTILITY_PARAMETERS[mode]
        operation = "utility"
    elif group == "replacer" and mode in REPLACER_PARAMETERS:
        allowed = REPLACER_PARAMETERS[mode]
        operation = "replacer"
    elif group == "editor" and mode in EDITOR_PARAMETERS:
        allowed = EDITOR_PARAMETERS[mode]
        operation = "editor"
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

    original_directory = Path.cwd()
    try:
        os.chdir(EDITOR_DIR)
        token = os.environ.get("GITHUB_TOKEN", "")

        logger.info(
            "Запуск операции: группа=%s, режим=%s.",
            group,
            mode,
        )

        if operation == "utility":
            result = de_utility_comment_map_builder.run_utility(mode, token, **parameters)
        elif operation == "replacer" and mode == "preview":
            result = de_replacer_preview.run_preview(
                token=token,
                search_text=parameters.get("search_text"),
                text_mode=parameters.get("text_mode", "string"),
                discussion_number=parameters.get("discussion_number"),
                comment_id=parameters.get("comment_id"),
            )
        elif operation == "replacer" and mode == "replace":
            result = de_replacer_replace.run_replace(
                token=token,
                search_text=parameters.get("search_text"),
                replacement_text=parameters.get("replacement_text"),
                text_mode=parameters.get("text_mode", "string"),
                discussion_number=parameters.get("discussion_number"),
                comment_id=parameters.get("comment_id"),
            )
        elif mode == "read-comment":
            result = de_editor_read_comment.run_read_comment(token, **parameters)
        else:
            result = de_editor_format_comment.run_format(
                teacher,
                token.strip(),
                parameters,
                request_timestamp,
            )

    except de_utility_comment_map_builder.UtilityError as error:
        raise DispatcherError(
            f"Операция {group}/{mode} завершилась с ошибкой: {error}"
        ) from error
    except de_replacer_preview.ReplacementError as error:
        raise DispatcherError(
            f"Операция {group}/{mode} завершилась с ошибкой: {error}"
        ) from error
    except de_replacer_replace.ReplacementError as error:
        raise DispatcherError(
            f"Операция {group}/{mode} завершилась с ошибкой: {error}"
        ) from error
    except de_editor_format_comment.EditorError as error:
        raise DispatcherError(
            f"Операция {group}/{mode} завершилась с ошибкой: {error}"
        ) from error
    except de_editor_read_comment.EditorError as error:
        raise DispatcherError(
            f"Операция {group}/{mode} завершилась с ошибкой: {error}"
        ) from error
    finally:
        os.chdir(original_directory)

    logger.info("Операция %s завершена.", mode)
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
