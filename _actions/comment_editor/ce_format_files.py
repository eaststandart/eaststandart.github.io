#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  ce_format_files.py
@about   Работа с подготовленными файлами Editor Format.
@purpose Загружает, создаёт и обновляет файлы предварительной подготовки комментариев.
@author  EastLab
@version 1.0.0
"""

import hashlib
import re
import shutil
import sys
from pathlib import Path
from ce_format_getdata import FormatError

def markdown_code_block(value):
    text = value or ""
    runs = [len(match.group(0)) for match in re.finditer(r"`+", text)]
    fence = "`" * max(3, (max(runs) + 1) if runs else 3)
    return fence + "markdown\n" + text + "\n" + fence

def current_display_matches(existing, body):
    """Сравнивает отображение комментария без учёта завершающих переводов строк."""
    section_pattern = re.compile(
        r"(### Markdown текущий[ \t]*\n[ \t]*\n)"
        r"(.*?)"
        r"(\n[ \t]*\n### Markdown обработаный)",
        re.S,
    )
    match = section_pattern.search(existing)
    if not match:
        raise FormatError("Cannot safely read the current-display section.")

    def extract_body(block):
        normalized = block.replace("\r\n", "\n").replace("\r", "\n")
        code_match = re.fullmatch(
            r"(?P<fence>\x60{3,})markdown\n(?P<body>.*)\n(?P=fence)",
            normalized,
            re.S,
        )
        return code_match.group("body").rstrip("\n") if code_match else None

    current_body = extract_body(match.group(2))
    expected_body = extract_body(markdown_code_block(body))
    return current_body is not None and current_body == expected_body

def update_current_display(existing, body):
    section_pattern = re.compile(
        r"(### Markdown текущий[ \t]*\n[ \t]*\n)"
        r"(.*?)"
        r"(\n[ \t]*\n### Markdown обработаный)",
        re.S,
    )
    match = section_pattern.search(existing)
    if not match:
        raise FormatError("Cannot safely update the current-display section.")

    refreshed = (
        existing[:match.start(2)]
        + markdown_code_block(body)
        + existing[match.end(2):]
    )
    refreshed = re.sub(
        r"(?m)^[ \t]*(?:current_body_ends_with_newline|formatted_body_ends_with_newline):[^\n]*\n?",
        "",
        refreshed,
    )
    return refreshed

def load_preparation_files(teacher, token):
    import ce_format_comment as operation
    EditorError = operation.EditorError
    api_get = operation.api_get
    API_BASE = operation.API_BASE
    BRANCH = operation.BRANCH
    PREPUBLISH_PATH = operation.PREPUBLISH_PATH
    WORK_DIR = operation.WORK_DIR
    response = api_get(f"{API_BASE}/contents/{PREPUBLISH_PATH}?ref={BRANCH}", token)
    try:
        entries = response.json()
    except ValueError as error:
        raise EditorError("GitHub вернул некорректный список подготовленных файлов.") from error
    if not isinstance(entries, list):
        raise EditorError("Каталог подготовленных файлов имеет неожиданный формат.")
    directory = WORK_DIR / "_prepublish"
    if directory.exists():
        shutil.rmtree(directory)
    directory.mkdir(parents=True, exist_ok=True)
    originals = {}
    original_shas = {}
    matching_entries = [
        entry for entry in entries
        if isinstance(entry, dict)
        and entry.get("type") == "file"
        and re.fullmatch(
            rf"discussion-\d+-\d+-{re.escape(teacher)}\.md",
            entry.get("name", ""),
        )
    ]
    print(
        f"[ce_format_comment] Preparation listing: entries={len(entries)}, "
        f"teacher={teacher}, matching_files={len(matching_entries)}",
        file=sys.stderr,
    )
    for entry in matching_entries:
        if not isinstance(entry, dict) or entry.get("type") != "file":
            continue
        name = entry.get("name", "")
        if not re.fullmatch(rf"discussion-\d+-\d+-{re.escape(teacher)}\.md", name):
            continue
        download_url = entry.get("download_url")
        if not isinstance(download_url, str) or not download_url:
            raise EditorError(
                f"Для подготовленного файла {name} отсутствует download_url."
            )
        file_response = api_get(download_url, token)
        try:
            raw_content = file_response.content
            content = raw_content.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise EditorError(
                f"Подготовленный файл {name} не является корректным UTF-8 файлом."
            ) from error
        finally:
            file_response.close()
        file_sha = entry.get("sha")
        if not isinstance(file_sha, str) or not file_sha:
            raise EditorError(
                f"Для подготовленного файла {name} отсутствует blob SHA."
            )
        downloaded_blob_sha = hashlib.sha1(
            f"blob {len(raw_content)}\0".encode("ascii") + raw_content
        ).hexdigest()
        sha_matches = downloaded_blob_sha == file_sha
        print(
            f"[ce_format_comment] Downloaded {name}: "
            f"listed_sha={file_sha}, downloaded_blob_sha={downloaded_blob_sha}, "
            f"sha_match={sha_matches}, listed_size={entry.get('size')}, "
            f"downloaded_bytes={len(raw_content)}",
            file=sys.stderr,
        )
        (directory / name).write_text(content, encoding="utf-8")
        originals[name] = content
        original_shas[name] = file_sha
    return directory, originals, original_shas



def set_frontmatter_timestamp(content, request_timestamp, teacher):
    """Обновляет timestamp и teacher во Front Matter существующего файла."""
    import ce_format_comment as operation
    EditorError = operation.EditorError
    if isinstance(request_timestamp, bool) or not isinstance(request_timestamp, int) or request_timestamp < 1:
        raise EditorError("Timestamp исходного запроса должен быть положительным целым числом.")
    if not isinstance(teacher, str) or not re.fullmatch(r"[A-Za-z0-9-]+", teacher):
        raise EditorError("В запросе указан недопустимый логин преподавателя.")

    match = re.match(
        r"\A---[ \t]*\r?\n(?P<frontmatter>.*?)(?P<closing>\r?\n---[ \t]*(?:\r?\n|\Z))",
        content,
        re.DOTALL,
    )
    if not match:
        raise EditorError("В существующем подготовленном файле отсутствует корректный Front Matter.")

    front_matter = match.group("frontmatter")
    newline = "\r\n" if "\r\n" in front_matter else "\n"
    lines = front_matter.splitlines()

    def find_field(key):
        matches = [
            (index, re.fullmatch(rf"{re.escape(key)}:[ \t]*(.*)", line))
            for index, line in enumerate(lines)
        ]
        matches = [(index, field) for index, field in matches if field]
        if len(matches) > 1:
            raise EditorError(f"В Front Matter поле {key} указано несколько раз.")
        return matches[0] if matches else (None, None)

    date_index, _ = find_field("date")
    if date_index is None:
        raise EditorError("В существующем подготовленном файле отсутствует поле date.")

    published_index, _ = find_field("published")
    if published_index is None:
        raise EditorError("В существующем подготовленном файле отсутствует поле published.")

    timestamp_index, _ = find_field("timestamp")
    if timestamp_index is not None:
        lines.pop(timestamp_index)

    teacher_index, teacher_match = find_field("teacher")
    if teacher_index is not None:
        current_teacher = teacher_match.group(1).strip().strip('"').strip("'")
        if current_teacher != teacher:
            raise EditorError("Поле teacher не совпадает с преподавателем в имени файла.")
        lines.pop(teacher_index)

    date_index, _ = find_field("date")
    lines.insert(date_index + 1, f"timestamp: {request_timestamp}")

    published_index, _ = find_field("published")
    lines.insert(published_index + 1, f"teacher: {teacher}")

    updated_front_matter = newline.join(lines)
    return (
        content[:match.start("frontmatter")]
        + updated_front_matter
        + content[match.end("frontmatter"):]
    )




def editor_create_change_file(item, updated, teacher, request_timestamp, file_results):
    """Создаёт подготовленный файл с метаданными для Editor."""
    import ce_format_comment as operation
    EditorError = operation.EditorError
    WORK_DIR = operation.WORK_DIR
    OWNER = operation.OWNER
    SOURCE_REPOSITORY = operation.SOURCE_REPOSITORY
    number = item["number"]
    comment_id = item["id"]
    created_at = item.get("created_at", "")
    date = created_at[:10] if isinstance(created_at, str) else ""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        raise EditorError(
            f"Для комментария {number}/{comment_id} GitHub не вернул корректную дату публикации."
        )
    if isinstance(request_timestamp, bool) or not isinstance(request_timestamp, int) or request_timestamp < 1:
        raise EditorError("Timestamp исходного запроса должен быть положительным целым числом.")
    resource = item["url"] or (
        f"https://github.com/{OWNER}/{SOURCE_REPOSITORY}/discussions/"
        f"{number}#discussioncomment-{comment_id}"
    )
    lines = [
        "---",
        "publish_as_bot: false",
        f"discussion_number: {number}",
        f"discussion_comment: {comment_id}",
        f"date: {date}",
        f"timestamp: {request_timestamp}",
        "published: false",
        f"teacher: {teacher}",
        f'resource: "{resource}"',
        "---",
        "",
        "### Markdown текущий",
        "",
        markdown_code_block(item["body"]),
        "",
        "### Markdown обработаный",
        "",
        markdown_code_block(updated),
        "",
    ]
    directory = WORK_DIR / "_prepublish"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"discussion-{number}-{comment_id}-{teacher}.md"
    source_hash = hashlib.sha256(item["body"].encode("utf-8")).hexdigest()
    formatted_hash = hashlib.sha256(updated.encode("utf-8")).hexdigest()
    print(
        f"[ce_format_comment] Format target #{number}/{comment_id}: "
        f"source_sha256={source_hash}, formatted_sha256={formatted_hash}, "
        f"proposed_change={updated != item['body']}"
    )
    if path.exists():
        existing = path.read_text(encoding="utf-8")
        after_heading = re.search(
            r"(?m)^### Markdown обработаный[ \\t]*$",
            existing,
        )
        if not after_heading:
            section_state = "heading_missing"
        elif not existing[after_heading.end():].strip():
            section_state = "heading_empty"
        else:
            section_state = "heading_filled"
        print(
            f"[ce_format_comment] Existing file {path.name}: "
            f"chars={len(existing)}, after_processing={section_state}"
        )

        if section_state in ("heading_missing", "heading_empty"):
            refreshed = "\n".join(lines)
            current_display_status = "пересоздано"
            after_processing_status = "пересоздано"
            print(
                f"[ce_format_comment] Recreate decision for {path.name}: "
                f"reason={section_state}"
            )
            print(f"Recreated: {path}")
        else:
            display_matches = current_display_matches(
                existing, item["body"]
            )
            print(
                f"[ce_format_comment] Current display comparison for {path.name}: "
                f"matches={display_matches}"
            )
            if display_matches:
                print(f"Unchanged: {path}")
                file_results.append({
                    "path": f"_prepublish/{path.name}",
                    "current_display": "без изменений",
                    "after_processing": "без изменений",
                })
                return "unchanged"

            refreshed = update_current_display(existing, item["body"])
            current_display_status = "обновлено"
            after_processing_status = "без изменений"
            print(f"Updated current display (preserved formatted section): {path}")
            refreshed = set_frontmatter_timestamp(refreshed, request_timestamp, teacher)

        if refreshed == existing:
            print(f"Unchanged: {path}")
            file_results.append({
                "path": f"_prepublish/{path.name}",
                "current_display": "без изменений",
                "after_processing": "без изменений",
            })
            return "unchanged"
        path.write_text(refreshed, encoding="utf-8")
        file_results.append({
            "path": f"_prepublish/{path.name}",
            "current_display": current_display_status,
            "after_processing": after_processing_status,
        })
        return "updated"
    if updated == item["body"]:
        file_results.append({
            "path": f"Комментарий {number}-{comment_id}",
            "current_display": "",
            "after_processing": "",
        })
        return "unchanged"
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Created: {path}")
    file_results.append({
        "path": f"_prepublish/{path.name}",
        "current_display": "пересоздано",
        "after_processing": "пересоздано",
    })
    return "created"



