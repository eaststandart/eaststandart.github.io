#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  der_replace_report.py
@about   Формирование отчётов режима Replace Replacer.
@purpose Создаёт Markdown-отчёты по результатам проверки и замены текста.
@author  EastLab
@version 1.0.0
"""

import os
from datetime import datetime, timezone


def report_code_lines(value):
    import der_replace as operation
    count_matches = operation.count_matches
    replacement_contexts = operation.replacement_contexts
    excerpt_for = operation.excerpt_for
    REPOSITORY = operation.REPOSITORY
    REPORT_FILE = operation.REPORT_FILE
    REPORT_SEARCH_TEXT = operation.REPORT_SEARCH_TEXT
    TARGET_PHRASE = operation.TARGET_PHRASE
    REPLACEMENT_PHRASE = operation.REPLACEMENT_PHRASE
    OWNER = operation.OWNER
    normalized = value.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    if normalized.endswith("\n"):
        lines.pop()
    return lines



def write_all_preview_report(results, search_text, text_mode):
    import der_replace as operation
    count_matches = operation.count_matches
    replacement_contexts = operation.replacement_contexts
    excerpt_for = operation.excerpt_for
    REPOSITORY = operation.REPOSITORY
    REPORT_FILE = operation.REPORT_FILE
    REPORT_SEARCH_TEXT = operation.REPORT_SEARCH_TEXT
    TARGET_PHRASE = operation.TARGET_PHRASE
    REPLACEMENT_PHRASE = operation.REPLACEMENT_PHRASE
    OWNER = operation.OWNER
    total_objects = 0
    total_occurrences = 0
    discussions_with_matches = 0
    matched_by_discussion = []

    for discussion, targets in results:
        matched = [
            item for item in targets
            if count_matches(item["body"], search_text, text_mode)
        ]
        occurrences = sum(
            count_matches(item["body"], search_text, text_mode)
            for item in matched
        )
        matched_by_discussion.append((discussion, matched))
        total_objects += len(matched)
        total_occurrences += occurrences
        if matched:
            discussions_with_matches += 1

    normalized_search = REPORT_SEARCH_TEXT.replace("\r\n", "\n").replace("\r", "\n")
    lines = [
        "---",
        f"repo: {REPOSITORY}",
        'title: "Отчет: предварительный просмотр замены"',
        f"data: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        "---",
        "### Детали отчёта",
        "",
        "- Область поиска: все открытые и закрытые дискуссии",
        f"- Формат поиска: {text_mode}",
        "- Поисковый текст:",
        "  ```text",
        *[f"  {line}" for line in report_code_lines(normalized_search)],
        "  ```",
        "- Условия поиска: с учётом регистра.",
        f"- Проверено дискуссий: {len(results)}",
        f"- Дискуссий с совпадениями: {discussions_with_matches}",
        f"- Объектов с совпадениями: {total_objects}",
        f"- Найдено вхождений: {total_occurrences}",
        "",
        "| Дискуссия | Найдено в | Как было | Как стало |",
        "|---|---|---|---|",
    ]

    for discussion, matched in matched_by_discussion:
        if not matched:
            lines.append(
                "| [{number}]({url}) | Совпадений не найдено | — | — |".format(
                    number=discussion["number"],
                    url=discussion.get("url", ""),
                )
            )
            continue

        for item in matched:
            count = count_matches(item["body"], search_text, text_mode)
            lines.append(
                "| {discussion} | {found_in} | {excerpt} | Не изменялось |".format(
                    discussion=discussion_cell(discussion["number"], item),
                    found_in=found_in_cell(item, count),
                    excerpt=markdown_cell(
                        excerpt_for(item["body"], search_text, text_mode)
                    ),
                )
            )

    os.makedirs("discussion-output", exist_ok=True)
    with open(REPORT_FILE, "w", encoding="utf-8") as report:
        report.write("\n".join(lines) + "\n")
    print(
        f"Checked discussions: {len(results)}; matching discussions: "
        f"{discussions_with_matches}; matching objects: {total_objects}; "
        f"exact occurrences: {total_occurrences}"
    )



def write_all_apply_report(results, search_text, replacement_text, replacements, remaining, text_mode):
    import der_replace as operation
    count_matches = operation.count_matches
    replacement_contexts = operation.replacement_contexts
    excerpt_for = operation.excerpt_for
    REPOSITORY = operation.REPOSITORY
    REPORT_FILE = operation.REPORT_FILE
    REPORT_SEARCH_TEXT = operation.REPORT_SEARCH_TEXT
    TARGET_PHRASE = operation.TARGET_PHRASE
    REPLACEMENT_PHRASE = operation.REPLACEMENT_PHRASE
    OWNER = operation.OWNER
    checked_comments = sum(
        1 for _, targets in results
        for item in targets if item["kind"] == "Комментарий"
    )
    checked_replies = sum(
        1 for _, targets in results
        for item in targets if item["kind"] == "Ответ"
    )
    matched_by_discussion = [
        [
            item for item in targets
            if count_matches(item["body"], search_text, text_mode)
        ]
        for _, targets in results
    ]
    discussions_with_matches = sum(bool(items) for items in matched_by_discussion)
    objects_with_matches = sum(len(items) for items in matched_by_discussion)
    total_occurrences = sum(
        count_matches(item["body"], search_text, text_mode)
        for items in matched_by_discussion
        for item in items
    )
    lines = [
        "---",
        f"repo: {REPOSITORY}",
        'title: "Отчет: замена текста"',
        f"data: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        "---",
        "### Детали отчёта",
        "",
        "- Область поиска: все открытые и закрытые дискуссии",
        f"- Формат поиска: {text_mode}",
        "- Поисковый текст:",
        "  ```text",
        *[f"  {line}" for line in report_code_lines(REPORT_SEARCH_TEXT)],
        "  ```",
        *([f"- Текст для замены: {replacement_text_label(replacement_text)}"] if replacement_text == "" else [
            "- Текст для замены:",
            "  ```text",
            *[f"  {line}" for line in report_code_lines(replacement_text)],
            "  ```",
        ]),
        "- Условия поиска: с учётом регистра.",
        f"- Проверено дискуссий: {len(results)}",
        f"- Проверено комментариев: {checked_comments}",
        f"- Проверено ответов: {checked_replies}",
        f"- Дискуссий с совпадениями: {discussions_with_matches}",
        f"- Объектов с совпадениями: {objects_with_matches}",
        f"- Найдено вхождений: {total_occurrences}",
        f"- Выполнено замен: {replacements}",
        f"- Повторная проверка, совпадений: {remaining}",
        "",
        "Заменялся только указанный текст в основном сообщении, комментариях и ответах.",
        "",
    ]
    if replacements:
        lines.extend([
            "| Дискуссия | Найдено в | Как было | Как стало |",
            "|---|---|---|---|",
        ])
    for discussion, targets in results:
        changed = [
            item for item in targets
            if count_matches(item["body"], search_text, text_mode)
        ]
        if not changed:
            continue
        for item in changed:
            count = count_matches(item["body"], search_text, text_mode)
            before, after = replacement_contexts(
                item["body"], search_text, replacement_text, text_mode
            )
            lines.append(
                "| {discussion} | {found_in} | {before} | {after} |".format(
                    discussion=discussion_cell(discussion["number"], item),
                    found_in=found_in_cell(item, count),
                    before=markdown_cell(before),
                    after=markdown_cell(after),
                )
            )
    os.makedirs("discussion-output", exist_ok=True)
    with open(REPORT_FILE, "w", encoding="utf-8") as report:
        report.write("\n".join(lines) + "\n")
    print(
        f"Checked discussions: {len(results)}; replacements: {replacements}; "
        f"remaining old occurrences: {remaining}"
    )



def markdown_cell(value):
    import der_replace as operation
    count_matches = operation.count_matches
    replacement_contexts = operation.replacement_contexts
    excerpt_for = operation.excerpt_for
    REPOSITORY = operation.REPOSITORY
    REPORT_FILE = operation.REPORT_FILE
    REPORT_SEARCH_TEXT = operation.REPORT_SEARCH_TEXT
    TARGET_PHRASE = operation.TARGET_PHRASE
    REPLACEMENT_PHRASE = operation.REPLACEMENT_PHRASE
    OWNER = operation.OWNER
    return str(value or "").replace("|", r"\|").replace("\r", " ").replace("\n", " ").strip()


def replacement_text_label(value):
    import der_replace as operation
    count_matches = operation.count_matches
    replacement_contexts = operation.replacement_contexts
    excerpt_for = operation.excerpt_for
    REPOSITORY = operation.REPOSITORY
    REPORT_FILE = operation.REPORT_FILE
    REPORT_SEARCH_TEXT = operation.REPORT_SEARCH_TEXT
    TARGET_PHRASE = operation.TARGET_PHRASE
    REPLACEMENT_PHRASE = operation.REPLACEMENT_PHRASE
    OWNER = operation.OWNER
    if value == "":
        return "пустая строка (совпадение удаляется)"
    return markdown_cell(value)



def discussion_cell(number, item):
    import der_replace as operation
    count_matches = operation.count_matches
    replacement_contexts = operation.replacement_contexts
    excerpt_for = operation.excerpt_for
    REPOSITORY = operation.REPOSITORY
    REPORT_FILE = operation.REPORT_FILE
    REPORT_SEARCH_TEXT = operation.REPORT_SEARCH_TEXT
    TARGET_PHRASE = operation.TARGET_PHRASE
    REPLACEMENT_PHRASE = operation.REPLACEMENT_PHRASE
    OWNER = operation.OWNER
    value = f"[{number}]({item.get('discussion_url', '')})"
    if item["database_id"] is not None:
        value += f"-[{item['database_id']}]({item['url']})"
    return value



def found_in_cell(item, count):
    import der_replace as operation
    count_matches = operation.count_matches
    replacement_contexts = operation.replacement_contexts
    excerpt_for = operation.excerpt_for
    REPOSITORY = operation.REPOSITORY
    REPORT_FILE = operation.REPORT_FILE
    REPORT_SEARCH_TEXT = operation.REPORT_SEARCH_TEXT
    TARGET_PHRASE = operation.TARGET_PHRASE
    REPLACEMENT_PHRASE = operation.REPLACEMENT_PHRASE
    OWNER = operation.OWNER
    return f"{markdown_cell(item['kind'])} / {count}"



def excerpt(body):
    import der_replace as operation
    count_matches = operation.count_matches
    replacement_contexts = operation.replacement_contexts
    excerpt_for = operation.excerpt_for
    REPOSITORY = operation.REPOSITORY
    REPORT_FILE = operation.REPORT_FILE
    REPORT_SEARCH_TEXT = operation.REPORT_SEARCH_TEXT
    TARGET_PHRASE = operation.TARGET_PHRASE
    REPLACEMENT_PHRASE = operation.REPLACEMENT_PHRASE
    OWNER = operation.OWNER
    position = body.find(TARGET_PHRASE)
    if position < 0:
        return ""
    start = max(0, position - 65)
    end = min(len(body), position + len(TARGET_PHRASE) + 65)
    value = body[start:end].replace("\r", " ").replace("\n", " ")
    if start:
        value = "…" + value
    if end < len(body):
        value += "…"
    return value



def write_report(number, mode, targets, replacements=0, remaining=None, text_mode="string"):
    import der_replace as operation
    count_matches = operation.count_matches
    replacement_contexts = operation.replacement_contexts
    excerpt_for = operation.excerpt_for
    REPOSITORY = operation.REPOSITORY
    REPORT_FILE = operation.REPORT_FILE
    REPORT_SEARCH_TEXT = operation.REPORT_SEARCH_TEXT
    TARGET_PHRASE = operation.TARGET_PHRASE
    REPLACEMENT_PHRASE = operation.REPLACEMENT_PHRASE
    OWNER = operation.OWNER
    matched = [item for item in targets if count_matches(item["body"], TARGET_PHRASE, text_mode)]
    total_matches = sum(count_matches(item["body"], TARGET_PHRASE, text_mode) for item in matched)
    lines = [
        "---",
        f"repo: {REPOSITORY}",
        f'title: "Отчет: {"предварительный просмотр замены" if mode == "preview" else "замена текста"}"',
        f"data: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        "---",
        "### Детали отчёта",
        "",
        f"- Область поиска: дискуссия #{number}",
        f"- Формат поиска: {text_mode}",
        "- Поисковый текст:",
        "  ```text",
        *[f"  {line}" for line in report_code_lines(REPORT_SEARCH_TEXT)],
        "  ```",
        "- Условия поиска: с учётом регистра.",
        f"- Проверено дискуссий: 1",
        f"- Проверено комментариев: {sum(1 for item in targets if item['kind'] == 'Комментарий')}",
        f"- Проверено ответов: {sum(1 for item in targets if item['kind'] == 'Ответ')}",
        f"- Дискуссий с совпадениями: {1 if matched else 0}",
        f"- Объектов с совпадениями: {len(matched)}",
        f"- Найдено вхождений: {total_matches}",
    ]
    if mode != "preview":
        lines.extend([
            *([f"- Текст для замены: {replacement_text_label(REPLACEMENT_PHRASE)}"] if REPLACEMENT_PHRASE == "" else [
                "- Текст для замены:",
                "  ```text",
                *[f"  {line}" for line in report_code_lines(REPLACEMENT_PHRASE)],
                "  ```",
            ]),
            f"- Выполнено замен: {replacements}",
            f"- Повторная проверка, совпадений: {remaining}",
        ])
    lines.extend([
        "",
        "| Дискуссия | Найдено в | Как было | Как стало |",
        "|---|---|---|---|",
    ])
    if matched:
        for item in matched:
            count = count_matches(item["body"], TARGET_PHRASE, text_mode)
            if mode == "preview":
                lines.append(
                    "| {discussion} | {found_in} | {excerpt} | Не изменялось (предварительный просмотр) |".format(
                        discussion=discussion_cell(number, item),
                        found_in=found_in_cell(item, count),
                        excerpt=markdown_cell(excerpt_for(item["body"], TARGET_PHRASE, text_mode)),
                    )
                )
            else:
                before, after = replacement_contexts(
                    item["body"], TARGET_PHRASE, REPLACEMENT_PHRASE, text_mode
                )
                lines.append(
                    "| {discussion} | {found_in} | {before} | {after} |".format(
                        discussion=discussion_cell(number, item),
                        found_in=found_in_cell(item, count),
                        before=markdown_cell(before),
                        after=markdown_cell(after),
                    )
                )
    else:
        lines.append(
            "| [{number}](https://github.com/{owner}/{repository}/discussions/{number}) | Совпадений не найдено | — | — |".format(
                number=number,
                owner=OWNER,
                repository=REPOSITORY,
            )
        )

    os.makedirs("discussion-output", exist_ok=True)
    with open(REPORT_FILE, "w", encoding="utf-8") as report:
        report.write("\n".join(lines) + "\n")
    print(f"Report saved to: {REPORT_FILE}")
    print(f"Matching objects: {len(matched)}; exact occurrences: {total_matches}")



