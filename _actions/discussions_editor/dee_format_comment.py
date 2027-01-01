#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  dee_format_comment.py
@about   Управление операцией Editor Format.
@purpose Проверяет параметры и настройки, запускает форматтер и координирует работу модулей файлов и отчёта.
@author  EastLab
@version 1.0.0
"""

import argparse
import base64
import contextlib
import io
import re
import time
from pathlib import Path

import requests
import de_github_api
import yaml

import dee_format_markdown as formatter
import dee_format_files
import dee_format_report
import dee_format_report_links

OWNER = "eaststandart"
SOURCE_REPOSITORY = "eastlab-discussions-editor"
BRANCH = "main"
API_BASE = f"https://api.github.com/repos/{OWNER}/{SOURCE_REPOSITORY}"
PREPUBLISH_PATH = "_discussions/prepublish"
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
    try:
        response = de_github_api.request(
            "GET", url, headers=headers, check_status=False
        )
    except requests.RequestException as error:
        raise EditorError(f"Ошибка GitHub API GET: {error}") from error

    if response.status_code < 200 or response.status_code >= 300:
        detail = response.text[:500]
        response.close()
        raise EditorError(
            f"GitHub API GET {url} вернул HTTP {response.status_code}: {detail}"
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
    if not isinstance(document, dict) or not isinstance(document.get("editor", {}), dict):
        raise EditorError(f"Файл настроек {path} должен содержать YAML-словарь editor.")
    return document["editor"]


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

    directory, originals, original_shas = dee_format_files.load_preparation_files(teacher)
    file_results = []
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
            formatter.create_change_files(
                token,
                args,
                lambda item, updated: dee_format_files.editor_create_change_file(
                    item, updated, teacher, request_timestamp, file_results
                ),
            )
    except formatter.FormatError as error:
        raise EditorError(str(error)) from error

    log_lines = log_stream.getvalue().strip().splitlines()
    video_debug_lines = [
        line for line in log_lines if line.startswith("[VIDEO DEBUG]")
    ]
    if video_debug_lines:
        print("\n".join(video_debug_lines))
    diagnostic_lines = [
        line for line in log_lines if line.startswith("[dee_format_comment]")
    ]
    file_log_prefixes = (
        "Created: ",
        "Recreated: ",
        "Updated current display (preserved formatted section): ",
        "Unchanged: ",
    )
    formatter_lines = [
        line for line in log_lines
        if not line.startswith("[dee_format_comment]")
        and not line.startswith("[VIDEO DEBUG]")
        and not line.startswith(file_log_prefixes)
    ]
    log_text = "\n".join(formatter_lines)
    report_content = dee_format_report.build_report(
        scope,
        discussion,
        selected_comment,
        file_results,
        dee_format_report.translate_formatter_log(log_text),
    )

    report_identifiers = []
    if scope == "custom":
        if discussion is not None:
            report_identifiers.append(str(discussion))
        if selected_comment is not None:
            report_identifiers.append(str(selected_comment))
    report_filename = "-".join(
        ["editor", "format", *report_identifiers, str(request_timestamp), teacher]
    ) + ".md"
    try:
        updated_report_links = dee_format_report_links.update_report_links(
            directory,
            file_results,
            report_filename,
            teacher,
        )
    except dee_format_report_links.FormatReportLinksError as error:
        raise EditorError(str(error)) from error
    if updated_report_links:
        print(
            "Ссылки на отчёт обновлены: "
            + ", ".join(sorted(updated_report_links))
        )

    changed_files = {}
    changed_file_shas = {}
    for path in sorted(directory.glob(f"discussion-*-{teacher}.md")):
        content = path.read_text(encoding="utf-8")
        if originals.get(path.name) != content:
            changed_files[path.name] = content
            changed_file_shas[path.name] = original_shas.get(path.name)

    return {
        "mode": "format",
        "filename": "editor-format-report.md",
        "content": report_content,
        "prepared_files": changed_files,
        "prepared_file_shas": changed_file_shas,
    }
