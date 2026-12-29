#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Функции форматирования для Discussions Editor."""

import re
from pathlib import Path

import requests

GRAPHQL_URL = "https://api.github.com/graphql"
OWNER = "eaststandart"
REPOSITORY = "eaststandart.github.io"
CHANGE_DIR = Path("_editor/working")
TIMEOUT = 30
VIDEO_EXTENSIONS = ("mp4", "mov", "webm", "m4v", "avi", "mkv", "ogv")



def create_change_files(token, args):
    selected = collect(token, args)
    image_total = video_total = changed = created = updated_files = 0

    for item in selected:
        updated, counts = format_body(item["body"])
        image_total += counts["images"]
        video_total += counts["videos"]
        if updated != item["body"]:
            changed += 1
        status = create_change_file(item, updated)
        if status == "created":
            created += 1
        elif status == "updated":
            updated_files += 1

    print(f"Comments checked: {len(selected)}")
    print(f"Images found for formatting: {image_total}")
    print(f"Video links found for formatting: {video_total}")
    print(f"Comments with proposed changes: {changed}")
    print(f"New preparation files created: {created}")
    print(f"Existing preparation files refreshed: {updated_files}")
    print("Comments updated: 0 (preparation-only mode)")
