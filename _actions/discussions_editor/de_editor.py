#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Обработчик чтения комментария для группы Editor."""

import re

from de_comment_reader import DiscussionCommentError, read_one_comment


class EditorError(Exception):
    """Ошибка выполнения режима Editor."""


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
