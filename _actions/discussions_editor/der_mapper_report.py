#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  der_mapper_report.py
@about   Формирование отчёта карты совпадений Replacer.
@purpose Создаёт Markdown-отчёт Mapper по собранным результатам поиска.
@author  EastLab
@version 1.0.0
"""

from datetime import datetime, timezone

REPOSITORY = "eaststandart.github.io"


def build_report(
    rows,
    discussion_count,
    comment_count,
    reply_count,
    search_text,
    text_mode,
    discussion_number,
):
        generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        normalized_search = search_text.replace("\r\n", "\n").replace("\r", "\n")
        search_text_header = [
            "- Поисковый текст:",
            "  ```text",
            *[f"  {line}" for line in normalized_search.split("\n")],
            "  ```",
            "- Условия поиска: без учёта регистра; учитываются и вхождения внутри других слов.",
        ]
        matched_discussions = {
            row.split("|", 3)[1].strip()
            for row in rows
        }
        matched_objects = {
            (row.split("|", 3)[1].strip(), row.split("|", 3)[2].strip())
            for row in rows
        }
        header = [
            "---",
            f"repo: {REPOSITORY}",
            'title: "Отчет: построение карты совпадений"',
            f"data: {generated_at}",
            "---",
            "### Детали отчёта",
            "",
            (
                "- Область поиска: "
                + (
                    "все открытые и закрытые дискуссии"
                    if discussion_number is None
                    else f"дискуссия #{discussion_number}"
                )
            ),
            f"- Формат поиска: {text_mode}",
            *search_text_header,
            f"- Проверено дискуссий: {discussion_count}",
            f"- Проверено комментариев: {comment_count}",
            f"- Проверено ответов: {reply_count}",
            f"- Дискуссий с совпадениями: {len(matched_discussions)}",
            f"- Объектов с совпадениями: {len(matched_objects)}",
            f"- Найдено вхождений: {len(rows)}",
            "",
            "| Дискуссия | Найдено в | Фрагмент текста |",
            "|---|---|---|",
        ]
        content = "\n".join(
            header
            + (
                rows
                or ["| — | Совпадений не найдено | — |"]
            )
        ) + "\n"
    
        stats = {
            "discussion_count": discussion_count,
            "comment_count": comment_count,
            "reply_count": reply_count,
            "occurrence_count": len(rows),
        }
        return content, stats
