#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  dee_format_report.py
@about   Формирование отчёта Editor Format.
@purpose Переводит журнал форматтера и собирает итоговый Markdown-отчёт.
@author  EastLab
@version 1.0.0
"""

import re
from datetime import datetime, timezone


def translate_formatter_log(log_text):
    """Переводит служебный журнал исходного форматтера для отчёта Editor."""
    translations = (
        ("Comments checked: ", "Проверено комментариев: "),
        ("Images found for formatting: ", "Изображений для форматирования: "),
        ("Video links found for formatting: ", "Ссылок на видео для форматирования: "),
        ("Comments with proposed changes: ", "Комментариев с предлагаемыми изменениями: "),
        ("New preparation files created: ", "Создано новых подготовленных файлов: "),
        ("Existing preparation files refreshed: ", "Обновлено существующих подготовленных файлов: "),
    )
    lines = []
    for line in log_text.splitlines():
        for source, target in translations:
            if line.startswith(source):
                line = target + line[len(source):]
                break
        lines.append(line)
    return "\n".join(lines)




def build_report(scope, discussion, selected_comment, file_results, log_text):
        formatter_stats = {
            line.partition(": ")[0]: line
            for line in log_text.splitlines()
            if ": " in line
        }
        fence = chr(96) * 3
        unchanged_without_file = sum(
            1 for result in file_results
            if result["path"].startswith("Комментарий ")
        )
        if scope == "targets":
            scope_label = "список целей из настроек преподавателя"
        elif discussion is not None or selected_comment is not None:
            scope_label = "выбор по указанным параметрам"
        else:
            scope_label = "все дискуссии (с учётом исключений)"
    
        table_results = [
            result for result in file_results
            if not result["path"].startswith("Комментарий ")
        ]
        report_lines = [
            "---",
            "repo: eaststandart.github.io",
            'title: "Отчет: форматирование комментариев"',
            f"data: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
            "---",
            "### Детали отчёта",
            "",
            f"- Область: {scope_label}",
            f"- Номер дискуссии: {discussion if discussion is not None else 'не указан'}",
            f"- ID комментария: {selected_comment if selected_comment is not None else 'не указан'}",
            f"- {formatter_stats.get('Проверено комментариев', '')}" if formatter_stats.get("Проверено комментариев") else "",
            f"- Комментариев без изменений: {unchanged_without_file}",
            f"- {formatter_stats.get('Комментариев с предлагаемыми изменениями', '')}" if formatter_stats.get("Комментариев с предлагаемыми изменениями") else "",
            f"- {formatter_stats.get('Создано новых подготовленных файлов', '')}" if formatter_stats.get("Создано новых подготовленных файлов") else "",
            f"- {formatter_stats.get('Обновлено существующих подготовленных файлов', '')}" if formatter_stats.get("Обновлено существующих подготовленных файлов") else "",
            f"- {formatter_stats.get('Изображений для форматирования', '')}" if formatter_stats.get("Изображений для форматирования") else "",
            f"- {formatter_stats.get('Ссылок на видео для форматирования', '')}" if formatter_stats.get("Ссылок на видео для форматирования") else "",
            "",
            "| Файл | Markdown текущий | Markdown обработаный |",
            "|---|---|---|",
        ]
        for result in sorted(
            table_results,
            key=lambda result: tuple(
                map(
                    int,
                    re.search(
                        r"discussion-(\d+)-(\d+)",
                        result["path"],
                    ).groups(),
                )
            ),
        ):
            report_lines.append(
                f"| " + chr(96) + result["path"].rsplit("/", 1)[-1] + chr(96)
                + f" | {result['current_display']} "
                + f" | {result['after_processing']} |"
            )
        report_lines.append("")
    return "\n".join(report_lines)
