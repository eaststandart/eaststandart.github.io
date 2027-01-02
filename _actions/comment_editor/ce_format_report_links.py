#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  ce_format_report_links.py
@about   Обновление ссылок на отчёты в подготовленных файлах Editor Format.
@purpose Обновляет только блок ссылки на отчёт в файлах, перечисленных в отчёте Format.
@author  EastLab
@version 1.0.0
"""

import re
from pathlib import Path


class FormatReportLinksError(Exception):
    """Ошибка обновления ссылки на отчёт Format."""


def update_report_links(directory, file_results, report_filename, teacher):
    """Обновляет блок «Отчет» только в подготовленных файлах из отчёта Format."""
    if not isinstance(report_filename, str) or Path(report_filename).name != report_filename:
        raise FormatReportLinksError("Получено недопустимое имя отчёта Format.")
    if not report_filename.endswith(".md"):
        raise FormatReportLinksError("Имя отчёта Format должно оканчиваться на .md.")
    if not isinstance(teacher, str) or not re.fullmatch(r"[A-Za-z0-9-]+", teacher):
        raise FormatReportLinksError("Получен недопустимый логин преподавателя.")

    report_name = Path(report_filename).stem
    report_block = (
        "> [!notes]- **Отчет**\n"
        f"> ![[../_report/{report_name}|{report_name}]]"
    )
    directory = Path(directory)
    updated_files = []

    for result in file_results:
        relative_path = result.get("path", "")
        if not isinstance(relative_path, str) or not relative_path.startswith("_prepublish/"):
            continue

        filename = relative_path.rsplit("/", 1)[-1]
        if not re.fullmatch(
            rf"discussion-\d+-\d+-{re.escape(teacher)}\.md",
            filename,
        ):
            raise FormatReportLinksError(
                f"В отчёте Format указано недопустимое имя подготовленного файла: {filename}."
            )

        path = directory / filename
        if not path.is_file():
            raise FormatReportLinksError(
                f"Подготовленный файл из отчёта Format не найден: {filename}."
            )

        content = path.read_text(encoding="utf-8")
        block_pattern = re.compile(
            r"(?m)^(> \[!notes\]- \*\*Отчет\*\*[ \t]*\r?\n> )"
            r"!\[\[\.\./_report/[^|\]\r\n]+(?:\|[^\]\r\n]+)?\]\]([ \t]*)$"
        )
        matches = list(block_pattern.finditer(content))
        if len(matches) > 1:
            raise FormatReportLinksError(
                f"В подготовленном файле {filename} найдено несколько блоков «Отчет»."
            )

        if matches:
            match = matches[0]
            refreshed = (
                content[:match.start()]
                + match.group(1)
                + f"![[../_report/{report_name}|{report_name}]]"
                + match.group(2)
                + content[match.end():]
            )
        else:
            front_matter = re.match(
                r"\A---[ \t]*\r?\n.*?\r?\n---[ \t]*(?:\r?\n)?",
                content,
                re.DOTALL,
            )
            if not front_matter:
                raise FormatReportLinksError(
                    f"В подготовленном файле {filename} отсутствует корректный Front Matter."
                )
            newline = "\r\n" if "\r\n" in content else "\n"
            remainder = content[front_matter.end():]
            separator = newline if remainder.startswith(("\n", "\r\n")) else newline * 2
            refreshed = (
                content[:front_matter.end()]
                + newline
                + report_block.replace("\n", newline)
                + separator
                + remainder
            )

        if refreshed != content:
            path.write_text(refreshed, encoding="utf-8")
            updated_files.append(filename)

    return updated_files
