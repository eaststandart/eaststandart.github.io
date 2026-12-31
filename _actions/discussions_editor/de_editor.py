#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Обработчик операций группы Editor GitHub Discussions."""

import argparse
import base64
import contextlib
import hashlib
import io
import re
import shutil
import sys
import time
from pathlib import Path

import requests
import yaml

import de_editor_formatter as formatter
from de_comment_reader import DiscussionCommentError, read_one_comment

OWNER = "eaststandart"
SOURCE_REPOSITORY = "eastlab-discussions-editor"
BRANCH = "main"
API_BASE = f"https://api.github.com/repos/{OWNER}/{SOURCE_REPOSITORY}"
PREPUBLISH_PATH = "_discussions/editor/prepublish"
CONFIG_PREFIX = "discussions-editor-"
TIMEOUT = 30
WORK_DIR = Path("_editor/working")


class EditorError(Exception):
    """Ошибка выполнения режима Editor."""


def api_get(url):
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "EastLab-Discussions-Editor",
    }
    retry_delays = (5, 15, 30)
    max_attempts = len(retry_delays) + 1

    for attempt in range(max_attempts):
        try:
            response = requests.get(url, headers=headers, timeout=TIMEOUT)
        except (requests.Timeout, requests.ConnectionError) as error:
            if attempt == max_attempts - 1:
                raise EditorError(
                    f"Сетевая ошибка после {max_attempts} попыток: {error}"
                ) from error
            delay = retry_delays[attempt]
            print(
                f"[de_editor] Временная сетевая ошибка GET {url}: {error}. "
                f"Повтор {attempt + 2}/{max_attempts} через {delay} сек.",
                file=sys.stderr,
            )
            time.sleep(delay)
            continue

        status = response.status_code
        retryable = status == 429 or 500 <= status <= 599

        if status == 403 and response.headers.get("X-RateLimit-Remaining") == "0":
            retryable = True

        if retryable:
            if attempt == max_attempts - 1:
                detail = response.text[:500]
                response.close()
                raise EditorError(
                    f"GitHub API вернул HTTP {status} после "
                    f"{max_attempts} попыток: {detail}"
                )
            delay = retry_delays[attempt]
            print(
                f"[de_editor] GitHub API вернул HTTP {status} для {url}. "
                f"Повтор {attempt + 2}/{max_attempts} через {delay} сек.",
                file=sys.stderr,
            )
            response.close()
            time.sleep(delay)
            continue

        if status < 200 or status >= 300:
            detail = response.text[:500]
            response.close()
            raise EditorError(
                f"GitHub API GET {url} вернул HTTP {status}: {detail}"
            )

        return response

    raise EditorError("Не удалось выполнить запрос к GitHub API.")

def load_teacher_config(teacher):
    if not isinstance(teacher, str) or not re.fullmatch(r"[A-Za-z0-9-]+", teacher):
        raise EditorError("В запросе указан недопустимый логин преподавателя.")
    path = f"_data/{CONFIG_PREFIX}{teacher}.yml"
    response = api_get(f"{API_BASE}/contents/{path}?ref={BRANCH}")
    try:
        payload = response.json()
        content = base64.b64decode(payload["content"]).decode("utf-8")
        document = yaml.safe_load(content) or {}
    except (ValueError, KeyError, TypeError, UnicodeError, yaml.YAMLError) as error:
        raise EditorError(f"Не удалось разобрать настройки преподавателя {teacher}: {error}") from error
    if not isinstance(document, dict) or not isinstance(document.get("editor", {}), dict):
        raise EditorError(f"Файл настроек {path} должен содержать YAML-словарь editor.")
    return document["editor"]


def load_preparation_files(teacher):
    response = api_get(f"{API_BASE}/contents/{PREPUBLISH_PATH}?ref={BRANCH}")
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
        f"[de_editor] Preparation listing: entries={len(entries)}, "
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
        file_response = api_get(download_url)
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
            f"[de_editor] Downloaded {name}: "
            f"listed_sha={file_sha}, downloaded_blob_sha={downloaded_blob_sha}, "
            f"sha_match={sha_matches}, listed_size={entry.get('size')}, "
            f"downloaded_bytes={len(raw_content)}",
            file=sys.stderr,
        )
        (directory / name).write_text(content, encoding="utf-8")
        originals[name] = content
        original_shas[name] = file_sha
    return directory, originals, original_shas


def parse_targets(config):
    format_config = config.get("format", {})
    if not isinstance(format_config, dict):
        raise EditorError("Секция editor.format в YAML должна быть словарём.")
    raw_targets = format_config.get("targets")
    if not isinstance(raw_targets, list) or not raw_targets:
        raise EditorError("В настройках преподавателя отсутствует непустой список editor.format.targets.")
    targets = []
    for item in raw_targets:
        if not isinstance(item, dict):
            raise EditorError("Каждый элемент editor.format.targets должен быть YAML-словарём.")
        try:
            number = int(item["discussion_number"])
            comment_id = int(item["comment_id"])
        except (KeyError, TypeError, ValueError) as error:
            raise EditorError("Каждая цель editor.format.targets должна содержать discussion_number и comment_id.") from error
        if number < 1 or comment_id < 1:
            raise EditorError("Идентификаторы editor.format.targets должны быть положительными.")
        pair = (number, comment_id)
        if pair in targets:
            raise EditorError(f"Повторяющаяся цель editor.format.targets: {number}:{comment_id}.")
        targets.append(pair)
    return targets


def parse_format_exclusions(config):
    format_config = config.get("format", {})
    if not isinstance(format_config, dict):
        raise EditorError("Секция editor.format в YAML должна быть словарём.")
    raw_exclusions = format_config.get("exclude", {}) or {}
    if not isinstance(raw_exclusions, dict):
        raise EditorError("Секция editor.format.exclude в YAML должна быть словарём.")

    raw_comments = raw_exclusions.get("comments", [])
    if not isinstance(raw_comments, list):
        raise EditorError("Список editor.format.exclude.comments должен быть YAML-списком.")
    excluded_comments = set()
    for value in raw_comments:
        try:
            comment_id = int(value)
        except (TypeError, ValueError) as error:
            raise EditorError("Каждый элемент editor.format.exclude.comments должен быть ID комментария.") from error
        if comment_id < 1:
            raise EditorError("ID editor.format.exclude.comments должны быть положительными.")
        if comment_id in excluded_comments:
            raise EditorError(f"Повторяющееся исключение editor.format.exclude.comments: {comment_id}.")
        excluded_comments.add(comment_id)

    raw_discussions = raw_exclusions.get("discussions", [])
    if not isinstance(raw_discussions, list):
        raise EditorError("Список editor.format.exclude.discussions должен быть YAML-списком.")
    excluded_discussions = set()
    for value in raw_discussions:
        try:
            number = int(value)
        except (TypeError, ValueError) as error:
            raise EditorError("Каждый элемент editor.format.exclude.discussions должен быть номером дискуссии.") from error
        if number < 1:
            raise EditorError("Номера editor.format.exclude.discussions должны быть положительными.")
        if number in excluded_discussions:
            raise EditorError(f"Повторяющееся исключение editor.format.exclude.discussions: {number}.")
        excluded_discussions.add(number)

    return excluded_comments, excluded_discussions


def set_frontmatter_timestamp(content, request_timestamp, teacher):
    """Обновляет timestamp и teacher во Front Matter существующего файла."""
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
        formatter.markdown_code_block(item["body"]),
        "",
        "### Markdown обработаный",
        "",
        formatter.markdown_code_block(updated),
        "",
    ]
    directory = formatter.CHANGE_DIR / "_prepublish"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"discussion-{number}-{comment_id}-{teacher}.md"
    source_hash = hashlib.sha256(item["body"].encode("utf-8")).hexdigest()
    formatted_hash = hashlib.sha256(updated.encode("utf-8")).hexdigest()
    print(
        f"[de_editor] Format target #{number}/{comment_id}: "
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
            f"[de_editor] Existing file {path.name}: "
            f"chars={len(existing)}, after_processing={section_state}"
        )

        if section_state in ("heading_missing", "heading_empty"):
            refreshed = "\n".join(lines)
            current_display_status = "пересоздано"
            after_processing_status = "пересоздано"
            print(
                f"[de_editor] Recreate decision for {path.name}: "
                f"reason={section_state}"
            )
            print(f"Recreated: {path}")
        else:
            display_matches = formatter.current_display_matches(
                existing, item["body"]
            )
            print(
                f"[de_editor] Current display comparison for {path.name}: "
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

            refreshed = formatter.update_current_display(existing, item["body"])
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
        "current_display": "обновлено",
        "after_processing": "пересоздано",
    })
    return "created"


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


def run_format(teacher, token, parameters, request_timestamp):
    if not token:
        raise EditorError("GITHUB_TOKEN не настроен.")
    if not isinstance(parameters, dict):
        raise EditorError("Параметры format должны быть JSON-объектом.")
    allowed = {"scope", "discussion_number", "comment_id"}
    unknown = set(parameters) - allowed
    if unknown:
        raise EditorError("Для режима format переданы неизвестные параметры: " + ", ".join(sorted(unknown)))
    scope = parameters.get("scope", "targets")
    if scope not in ("targets", "custom"):
        raise EditorError("Параметр scope должен быть targets или custom.")
    discussion_number = parameters.get("discussion_number")
    comment_id = parameters.get("comment_id")
    if comment_id not in (None, "") and discussion_number in (None, ""):
        raise EditorError("Укажите номер обсуждения.")
    if scope == "targets" and (discussion_number not in (None, "") or comment_id not in (None, "")):
        raise EditorError("Для выбора targets очистите поля номера дискуссии и комментария.")
    config = load_teacher_config(teacher)
    targets = parse_targets(config) if scope == "targets" else None
    excluded_comments, excluded_discussions = parse_format_exclusions(config)
    discussion = None
    selected_comment = None
    if scope == "custom":
        if discussion_number not in (None, ""):
            if not re.fullmatch(r"\d+", str(discussion_number)) or int(discussion_number) < 1:
                raise EditorError("Номер дискуссии должен быть положительным числом.")
            discussion = int(discussion_number)
        if comment_id not in (None, ""):
            if not re.fullmatch(r"\d+", str(comment_id)) or int(comment_id) < 1:
                raise EditorError("ID комментария должен быть положительным числом.")
            selected_comment = int(comment_id)

    directory, originals, original_shas = load_preparation_files(teacher)
    file_results = []
    formatter.CHANGE_DIR = WORK_DIR
    formatter.create_change_file = lambda item, updated: editor_create_change_file(
        item, updated, teacher, request_timestamp, file_results
    )
    args = argparse.Namespace(
        target_comment=targets or [],
        discussion=discussion,
        comment_id=selected_comment,
        excluded_comments=excluded_comments,
        excluded_discussions=excluded_discussions,
    )
    log_stream = io.StringIO()
    try:
        with contextlib.redirect_stdout(log_stream):
            formatter.create_change_files(token, args)
    except formatter.FormatError as error:
        raise EditorError(str(error)) from error

    changed_files = {}
    changed_file_shas = {}
    for path in sorted(directory.glob(f"discussion-*-{teacher}.md")):
        content = path.read_text(encoding="utf-8")
        if originals.get(path.name) != content:
            changed_files[path.name] = content
            changed_file_shas[path.name] = original_shas.get(path.name)

    log_lines = log_stream.getvalue().strip().splitlines()
    diagnostic_lines = [
        line for line in log_lines if line.startswith("[de_editor]")
    ]
    file_log_prefixes = (
        "Created: ",
        "Recreated: ",
        "Updated current display (preserved formatted section): ",
        "Unchanged: ",
    )
    formatter_lines = [
        line for line in log_lines
        if not line.startswith("[de_editor]")
        and not line.startswith(file_log_prefixes)
    ]
    log_text = translate_formatter_log("\n".join(formatter_lines))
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
        "# Форматирование комментариев",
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
    report_lines.extend([
        "",
        f"- Преподаватель: {teacher}",
        f"- Область: {scope_label}",
        f"- Номер дискуссии: {discussion if discussion is not None else 'не указан'}",
        f"- ID комментария: {selected_comment if selected_comment is not None else 'не указан'}",
        formatter_stats.get("Проверено комментариев", ""),
        f"- Изменения не требуются. Файлов: {unchanged_without_file}",
        formatter_stats.get("Комментариев с предлагаемыми изменениями", ""),
        formatter_stats.get("Создано новых подготовленных файлов", ""),
        formatter_stats.get("Обновлено существующих подготовленных файлов", ""),
        formatter_stats.get("Изображений для форматирования", ""),
        formatter_stats.get("Ссылок на видео для форматирования", ""),
        "",
    ])
    if diagnostic_lines:
        report_lines.extend([
            "### Диагностика",
            "",
            fence + "text",
            "\n".join(diagnostic_lines),
            fence,
            "",
        ])
    return {
        "mode": "format",
        "filename": "editor-format-report.md",
        "content": "\n".join(report_lines),
        "prepared_files": changed_files,
        "prepared_file_shas": changed_file_shas,
    }


def run_read_comment(token, discussion_number, comment_id):
    """Читает один комментарий для режима Editor / read-comment."""
    if not isinstance(token, str) or not token.strip():
        raise EditorError("GitHub token is not configured.")

    identifiers = {}
    for name, value in (
        ("discussion_number", discussion_number),
        ("comment_id", comment_id),
    ):
        if isinstance(value, bool) or not re.fullmatch(r"\d+", str(value)):
            raise EditorError(f"{name} must be a positive integer.")
        number = int(value)
        if str(value).strip() != str(number) or number < 1:
            raise EditorError(f"{name} must be a positive integer.")
        identifiers[name] = number

    try:
        content, metadata = read_one_comment(
            token=token.strip(),
            discussion_number=identifiers["discussion_number"],
            comment_id=identifiers["comment_id"],
        )
    except DiscussionCommentError as error:
        raise EditorError(str(error)) from error

    return {
        "mode": "read-comment",
        "filename": "discussion-comment.md",
        "content": content,
        "metadata": metadata,
    }
