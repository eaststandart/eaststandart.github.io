#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  discussion_editor_request.py
@about   Приём и выполнение JSON-запроса Редактора дискуссий.
@purpose Выполняет поддерживаемый режим, сохраняет результат в репозитории Редактора и отдельно подтверждает завершение запроса.
@author  EastLab
@version 1.0.0
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path


EDITOR_DIR = Path("_editor")
REQUEST_NAME_PATTERN = re.compile(r"^request-(\d+)\.json$")
MODE_GROUPS = {
    "preview": "main",
    "replace": "main",
    "build-map": "utility",
    "read-comment": "utility",
    "format": "manager",
    "publish": "manager",
}
RESULT_FILES = {
    "build-map": ("discussion-map.md", "_data/discussion-map.md"),
    "read-comment": ("discussion-comment.md", "_data/discussion-comment.md"),
}


class RequestProcessingError(Exception):
    """Raised when a remote editor request cannot be completed."""


def load_request():
    raw_payload = os.environ.get("REQUEST_PAYLOAD", "")
    try:
        payload = json.loads(raw_payload)
    except json.JSONDecodeError as error:
        raise RequestProcessingError(
            "repository_dispatch client_payload is not valid JSON."
        ) from error

    if not isinstance(payload, dict):
        raise RequestProcessingError("client_payload must be a JSON object.")

    request_file = payload.get("request_file")
    if not isinstance(request_file, str) or not REQUEST_NAME_PATTERN.fullmatch(request_file):
        raise RequestProcessingError("request_file has an invalid name.")

    request = payload.get("request")
    if not isinstance(request, dict):
        raise RequestProcessingError("client_payload.request must be an object.")

    source_path = EDITOR_DIR / "_output" / request_file
    if not source_path.is_file():
        raise RequestProcessingError(
            f"Queued request {request_file} was not found in the Editor repository _output."
        )

    try:
        stored_request = json.loads(source_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise RequestProcessingError(
            f"Cannot read queued request {request_file}: {error}"
        ) from error

    if stored_request != request:
        raise RequestProcessingError(
            "The request in client_payload does not match the queued JSON file."
        )

    group = request.get("group")
    mode = request.get("mode")
    if not isinstance(group, str) or not isinstance(mode, str):
        raise RequestProcessingError("Request must contain group and mode.")
    if MODE_GROUPS.get(mode) != group:
        raise RequestProcessingError(
            f"Mode {mode!r} does not belong to group {group!r}."
        )

    parameters = request.get("parameters", {})
    if not isinstance(parameters, dict):
        raise RequestProcessingError("Request parameters must be a JSON object.")

    return request_file, request, group, mode, parameters


def run_editor_request(group, mode, parameters):
    if group != "utility":
        raise RequestProcessingError(
            f"The {group} subsystem is not implemented in the Editor yet; "
            f"mode {mode} was not executed. The request will remain in _output."
        )

    command = [
        sys.executable,
        "_actions/discussions_editor.py",
        "--group",
        group,
        "--mode",
        mode,
    ]

    allowed_parameters = {
        "search_text": "--search-text",
        "text_mode": "--text-mode",
        "discussion_number": "--discussion-number",
        "comment_id": "--comment-id",
    }
    unknown = set(parameters) - set(allowed_parameters)
    if unknown:
        raise RequestProcessingError(
            "Unsupported parameters for this request: "
            + ", ".join(sorted(unknown))
        )

    for key, option in allowed_parameters.items():
        value = parameters.get(key)
        if value is not None:
            command.extend([option, str(value)])

    environment = os.environ.copy()
    environment["GITHUB_TOKEN"] = os.environ.get("GITHUB_TOKEN", "")

    try:
        completed = subprocess.run(
            command,
            cwd=EDITOR_DIR,
            env=environment,
            check=True,
            capture_output=True,
            text=True,
        )
    except subprocess.CalledProcessError as error:
        details = error.stderr.strip() or error.stdout.strip()
        raise RequestProcessingError(
            f"Editor operation {mode} failed: {details}"
        ) from error

    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError as error:
        raise RequestProcessingError(
            "Editor returned an invalid JSON result."
        ) from error

    if not isinstance(result, dict) or result.get("mode") != mode:
        raise RequestProcessingError(
            "Editor returned an unexpected result structure."
        )

    if mode not in RESULT_FILES:
        raise RequestProcessingError(
            f"No result destination is configured for mode {mode}."
        )

    expected_filename, destination_relative = RESULT_FILES[mode]
    if result.get("filename") != expected_filename:
        raise RequestProcessingError(
            f"Editor returned an unexpected result filename for {mode}."
        )

    content = result.get("content")
    if not isinstance(content, str):
        raise RequestProcessingError("Editor result content must be Markdown text.")

    destination = EDITOR_DIR / destination_relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(content, encoding="utf-8")

    artifact_name = (
        "discussion-occurrence-map"
        if mode == "build-map"
        else (
            f"discussion-comment-{parameters['discussion_number']}-"
            f"{parameters['comment_id']}"
        )
    )
    artifact_path = str(destination)

    output_path = os.environ.get("GITHUB_OUTPUT")
    if output_path:
        with open(output_path, "a", encoding="utf-8") as output:
            output.write(f"artifact_name={artifact_name}\n")
            output.write(f"artifact_path={artifact_path}\n")

    print(f"Successfully generated {destination_relative}.")
    print("The request has not yet been removed from _output.")


def complete_request(request_file):
    output_path = EDITOR_DIR / "_output" / request_file
    if not output_path.is_file():
        raise RequestProcessingError(
            f"Cannot complete request: {request_file} is no longer in _output."
        )

    commands = [
        ["git", "add", "--", "_data"],
        ["git", "rm", "--", f"_output/{request_file}"],
        ["git", "config", "user.name", "github-actions[bot]"],
        [
            "git",
            "config",
            "user.email",
            "41898282+github-actions[bot]@users.noreply.github.com",
        ],
        ["git", "commit", "-m", f"Complete Discussions Editor request {request_file}"],
        ["git", "push", "origin", "HEAD:main"],
    ]

    for command in commands:
        try:
            subprocess.run(
                command,
                cwd=EDITOR_DIR,
                check=True,
                capture_output=True,
                text=True,
            )
        except subprocess.CalledProcessError as error:
            details = error.stderr.strip() or error.stdout.strip()
            raise RequestProcessingError(
                f"Could not complete the queued request ({' '.join(command)}): {details}"
            ) from error

    print(f"Request {request_file} was removed from _output after successful processing.")


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in ("process", "complete"):
        raise RequestProcessingError("Expected one action: process or complete.")

    request_file, request, group, mode, parameters = load_request()
    if sys.argv[1] == "process":
        run_editor_request(group, mode, parameters)
    else:
        complete_request(request_file)


if __name__ == "__main__":
    try:
        main()
    except RequestProcessingError as error:
        print(f"Discussion Editor request error: {error}", file=sys.stderr)
        raise SystemExit(1)
