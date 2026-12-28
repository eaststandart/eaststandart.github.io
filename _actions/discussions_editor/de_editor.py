#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Подсистема форматирования комментариев GitHub Discussions."""

import argparse
import base64
import contextlib
import hashlib
import io
import re
import shutil
import sys
from pathlib import Path

import requests
import yaml

FORMATTER_DIR = Path(__file__).resolve().parents[1] / "discussion_formatter"
sys.path.insert(0, str(FORMATTER_DIR))
import discussion_formatter as formatter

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
    try:
        response = requests.get(url, headers={
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "EastLab-Discussions-Editor",
        }, timeout=TIMEOUT)
    except requests.RequestException as error:
        raise EditorError(f"Не удалось получить данные из GitHub: {error}") from error
    if response.status_code != 200:
        raise EditorError(
            f"GitHub API GET {url} вернул HTTP {response.status_code}: "
            f"{response.text[:500]}"
        )
    return response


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
    if not isinstance(document, dict) or not isinstance(document.get("config", {}), dict):
        raise EditorError(f"Файл настроек {path} должен содержать YAML-словарь config.")
    return document["config"]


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
    for entry in entries:
        if not isinstance(entry, dict) or entry.get("type") != "file":
            continue
        name = entry.get("name", "")
        if not re.fullmatch(rf"discussion-\d+-\d+-{re.escape(teacher)}\.md", name):
            continue
        download_url = entry.get("download_url")
        if not isinstance(download_url, str) or not download_url:
            raise EditorError(f"Для подготовленного файла {name} отсутствует download_url.")
        file_response = api_get(download_url)
        content = file_response.text
        (directory / name).write_text(content, encoding="utf-8")
        originals[name] = content
        original_shas[name] = entry.get("sha")
    return directory, originals, original_shas


def parse_targets(config):
    format_config = config.get("format", {})
    if not isinstance(format_config, dict):
        raise EditorError("Секция config.format в YAML должна быть словарём.")
    raw_targets = format_config.get("targets")
    if not isinstance(raw_targets, list) or not raw_targets:
        raise EditorError("В настройках преподавателя отсутствует непустой список format.targets.")
    targets = []
    for item in raw_targets:
        if not isinstance(item, dict):
            raise EditorError("Каждый элемент format.targets должен быть YAML-словарём.")
        try:
            number = int(item["discussion_number"])
            comment_id = int(item["comment_id"])
        except (KeyError, TypeError, ValueError) as error:
            raise EditorError("Каждая цель format.targets должна содержать discussion_number и comment_id.") from error
        if number < 1 or comment_id < 1:
            raise EditorError("Идентификаторы format.targets должны быть положительными.")
        pair = (number, comment_id)
        if pair in targets:
            raise EditorError(f"Повторяющаяся цель format.targets: {number}:{comment_id}.")
        targets.append(pair)
    return targets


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



def update_editor_preparation_content(existing, body, updated):
    """Обновляет текущее отображение и заполняет отсутствующее или пустое оформление."""
    after_pattern = re.compile(r"(?m)^### (?:После обработки|После форматирования)[ \t]*$")
    after_matches = list(after_pattern.finditer(existing))
    if len(after_matches) > 1:
        raise EditorError("В подготовленном файле найдено несколько разделов «После обработки».")

    if after_matches:
        refreshed = formatter.update_current_display(existing, body)
        refreshed = re.sub(
            r"(?m)^### После форматирования[ \t]*$",
            "### После обработки",
            refreshed,
            count=1,
        )
        after_heading = re.search(r"(?m)^### После обработки[ \t]*$", refreshed)
        if not after_heading:
            raise EditorError("Не удалось найти раздел «После обработки» в подготовленном файле.")
        if refreshed[after_heading.end():].strip():
            return refreshed

        newline = "\r\n" if "\r\n" in refreshed else "\n"
        formatted_block = formatter.markdown_code_block(updated).replace("\n", newline)
        return refreshed[:after_heading.end()] + newline * 2 + formatted_block + newline

    current_pattern = re.compile(
        r"(### Текущее отображение[ \t]*\r?\n[ \t]*\r?\n)(.*)\Z",
        re.S,
    )
    current_match = current_pattern.search(existing)
    if not current_match:
        raise EditorError("Не удалось безопасно обновить раздел «Текущее отображение».")

    newline = "\r\n" if "\r\n" in existing else "\n"
    current_block = formatter.markdown_code_block(body).replace("\n", newline)
    formatted_block = formatter.markdown_code_block(updated).replace("\n", newline)
    return (
        existing[:current_match.start(2)]
        + current_block
        + newline * 2
        + "### После обработки"
        + newline * 2
        + formatted_block
        + newline
    )



def log_editor_format_diagnostics(label, value):
    """Временно фиксирует расположение повторных пустых строк для одного комментария."""
    lines = (value or "").splitlines()
    blank_runs = []
    index = 0
    while index < len(lines):
        if lines[index].strip():
            index += 1
            continue
        start = index
        while index < len(lines) and not lines[index].strip():
            index += 1
        count = index - start
        if count >= 2:
            previous = lines[start - 1].strip() if start else ""
            following = lines[index].strip() if index < len(lines) else ""
            blank_runs.append(
                f"{start + 1}-{index} ({count}); "
                f"before={previous[:100]!r}; after={following[:100]!r}"
            )

    digest = hashlib.sha256((value or "").encode("utf-8")).hexdigest()[:16]
    print(
        f"[FORMAT-DIAGNOSTIC] {label}: "
        f"chars={len(value or '')}, lines={len(lines)}, sha256={digest}",
        file=sys.stderr,
    )
    for run in blank_runs:
        print(f"[FORMAT-DIAGNOSTIC] repeated blank lines: {run}", file=sys.stderr)
    if not blank_runs:
        print("[FORMAT-DIAGNOSTIC] repeated blank lines: none", file=sys.stderr)


def editor_create_change_file(item, updated, teacher, request_timestamp):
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
        "### Текущее отображение",
        "",
        formatter.markdown_code_block(item["body"]),
        "",
        "### После обработки",
        "",
        formatter.markdown_code_block(updated),
        "",
    ]
    directory = formatter.CHANGE_DIR / "_prepublish"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"discussion-{number}-{comment_id}-{teacher}.md"
    if path.exists():
        existing = path.read_text(encoding="utf-8")
        diagnostic_target = number == 19 and comment_id == 17443385
        if diagnostic_target:
            log_editor_format_diagnostics("body перед format_body", item["body"])
            log_editor_format_diagnostics("updated после format_body", updated)
        refreshed = update_editor_preparation_content(existing, item["body"], updated)
        if diagnostic_target:
            log_editor_format_diagnostics("файл после update_editor_preparation_content", refreshed)
        refreshed = set_frontmatter_timestamp(refreshed, request_timestamp, teacher)
        if refreshed == existing:
            print(f"Unchanged: {path}")
            return "unchanged"
        path.write_text(refreshed, encoding="utf-8")
        print(f"Updated current display (preserved formatted section): {path}")
        return "updated"
    if updated == item["body"]:
        return "unchanged"
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Created: {path}")
    return "created"



def translate_formatter_log(log_text):
    """Переводит служебный журнал исходного форматтера для отчёта Editor."""
    translations = (
        ("Created: ", "Создан файл: "),
        ("Updated current display (preserved formatted section): ",
         "Обновлено исходное отображение (раздел после обработки сохранён): "),
        ("Unchanged: ", "Без изменений: "),
        ("Comments checked: ", "Проверено комментариев: "),
        ("Images found for formatting: ", "Изображений для форматирования: "),
        ("Video links found for formatting: ", "Ссылок на видео для форматирования: "),
        ("Comments with proposed changes: ", "Комментариев с предлагаемыми изменениями: "),
        ("New preparation files created: ", "Создано новых подготовленных файлов: "),
        ("Existing preparation files refreshed: ", "Обновлено существующих подготовленных файлов: "),
        ("Comments updated: 0 (preparation-only mode)",
         "Комментариев в GitHub обновлено: 0 (режим только подготовки)"),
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
    formatter.CHANGE_DIR = WORK_DIR
    formatter.create_change_file = lambda item, updated: editor_create_change_file(item, updated, teacher, request_timestamp)
    args = argparse.Namespace(
        target_comment=targets or [],
        discussion=discussion,
        comment_id=selected_comment,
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

    log_text = translate_formatter_log(log_stream.getvalue().strip())
    fence = chr(96) * 3
    report_lines = [
        "# Форматирование комментариев",
        "",
        f"- Преподаватель: {teacher}",
        f"- Область: {'targets из настроек преподавателя' if scope == 'targets' else 'по указанным параметрам'}",
        f"- Номер дискуссии: {discussion if discussion is not None else 'не указан'}",
        f"- ID комментария: {selected_comment if selected_comment is not None else 'не указан'}",
        f"- Новых или обновлённых файлов: {len(changed_files)}",
        "- Комментарии GitHub не изменялись.",
        "",
        "## Отчёт исходного форматтера",
        "",
        fence + "text",
        log_text or "Форматирование не вернуло сообщений.",
        fence,
        "",
    ]
    return {
        "mode": "format",
        "filename": "editor-format-report.md",
        "content": "\n".join(report_lines),
        "prepared_files": changed_files,
        "prepared_file_shas": changed_file_shas,
    }
