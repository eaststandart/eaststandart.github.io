#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  de_gate_closer.py
@about   Модуль закрытия шлюза запросов Редактора дискуссий.
@purpose После успешной обработки и загрузки Artifact фиксирует _data и удаляет только обработанный JSON-запрос из _output.
@author  EastLab
@version 1.0.0
"""

import os
import re
import subprocess
import sys
from pathlib import Path


EDITOR_DIR = Path("_editor")
REQUEST_NAME_PATTERN = re.compile(r"^request-(\d+)\.json$")


class GateCloserError(Exception):
    """Ошибка безопасного завершения запроса."""


def _run(command):
    try:
        return subprocess.run(
            command,
            cwd=EDITOR_DIR,
            check=True,
            capture_output=True,
            text=True,
        )
    except subprocess.CalledProcessError as error:
        details = error.stderr.strip() or error.stdout.strip()
        raise GateCloserError(
            f"Команда {' '.join(command)} завершилась ошибкой: {details}"
        ) from error


def close_gate(request_file, processing_confirmed=False):
    """Фиксирует результат и удаляет из _output только обработанный запрос."""
    if processing_confirmed is not True:
        raise GateCloserError(
            "Очистка запрещена: успешная обработка и загрузка Artifact не подтверждены."
        )
    if (
        not isinstance(request_file, str)
        or not REQUEST_NAME_PATTERN.fullmatch(request_file)
    ):
        raise GateCloserError("Имя файла запроса имеет недопустимый формат.")

    request_path = EDITOR_DIR / "_output" / request_file
    if not request_path.is_file():
        raise GateCloserError(
            f"Нельзя завершить запрос: {request_file} отсутствует в _output."
        )

    _run(["git", "add", "--", "_data"])
    _run(["git", "rm", "--", f"_output/{request_file}"])
    _run(["git", "config", "user.name", "github-actions[bot]"])
    _run([
        "git", "config", "user.email",
        "41898282+github-actions[bot]@users.noreply.github.com",
    ])
    _run([
        "git", "commit", "-m",
        f"Complete Discussions Editor request {request_file}",
    ])
    _run(["git", "push", "origin", "HEAD:main"])

    print(
        f"Запрос {request_file} удалён из _output после успешной обработки."
    )


def main():
    request_file = os.environ.get("REQUEST_FILE", "").strip()
    close_gate(request_file, processing_confirmed=True)


if __name__ == "__main__":
    try:
        main()
    except GateCloserError as error:
        print(f"Discussion Editor gate closer error: {error}", file=sys.stderr)
        raise SystemExit(1)
