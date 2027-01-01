#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  dee_format_markdown.py
@about   Анализ и преобразование содержимого комментариев GitHub Discussions.
@purpose Обрабатывает Markdown, HTML, изображения и видеоссылки, формируя предлагаемое содержимое.
@author  EastLab
@version 1.0.0
"""

import html
import re
import dee_format_getdata as getdata

FormatError = getdata.FormatError
VIDEO_EXTENSIONS = ("mp4", "mov", "webm", "m4v", "avi", "mkv", "ogv")

def attrs(tag):
    result = {}
    pattern = r"""([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s/>]+))"""
    for match in re.finditer(pattern, tag):
        result[match.group(1).lower()] = next(
            value for value in match.groups()[1:] if value is not None
        )
    return result

def anchor_ranges(body):
    return [
        (match.start(), match.end())
        for match in re.finditer(r"<a\b[^>]*>.*?</a\s*>", body, re.I | re.S)
    ]

def inside_ranges(start, end, ranges):
    return any(start >= left and end <= right for left, right in ranges)

def inside_tag_content(body, position, tag):
    before = body[:position]
    opens = len(re.findall(r"<" + tag + r"\b[^>]*>", before, re.I))
    closes = len(re.findall(r"</" + tag + r"\s*>", before, re.I))
    return opens > closes

def next_content_needs_photo_separator(body, end, start):
    # Не добавляем разделитель внутри существующих HTML-контейнеров.
    if inside_tag_content(body, start, "p") or inside_tag_content(body, start, "details"):
        return False

    following = body[end:]
    stripped = following.lstrip()
    if not stripped:
        return False
    if re.match(r"^(?:#{1,6}\s|<h[1-6]\b)", stripped, re.I):
        return False
    if re.match(r"^(?:<p\b[^>]*>\s*</p\s*>|<br\b|&thinsp;)", stripped, re.I):
        return False
    if re.match(r"^(?:</p\s*>|</details\s*>)", stripped, re.I):
        return False
    return True

def format_images(body):
    found = list(re.finditer(r"<img\b[^>]*>", body, re.I | re.S))
    protected = anchor_ranges(body)
    eligible = []
    for match in found:
        values = attrs(match.group(0))
        src = values.get("src", "").strip()
        if (
            src and re.match(r"^https?://", src, re.I)
            and not inside_ranges(match.start(), match.end(), protected)
            and not inside_tag_content(body, match.start(), "p")
            and not inside_tag_content(body, match.start(), "details")
        ):
            eligible.append((match, values))

    if not eligible:
        return body, 0, 0

    groups, current, previous_end = [], [], None
    for item in eligible:
        match = item[0]
        gap = body[previous_end:match.start()] if previous_end is not None else ""
        if current and re.search(r"\n[ \t]*\n", gap):
            groups.append(current)
            current = []
        current.append(item)
        previous_end = match.end()
    if current:
        groups.append(current)

    replacements = []
    for group in groups:
        lines = ["<div>"]
        for match, values in group:
            src = values["src"].strip()
            dimensions = []
            for key in ("width", "height"):
                if values.get(key):
                    dimensions.append(
                        f'{key}="{values[key]}"'
                    )
            alt = values.get("alt", "")
            dimensions.extend([
                f'alt="{alt}"',
                f'src="{src}"',
            ])
            lines.extend([
                f'  <a href="{src}">',
                "    <img " + " ".join(dimensions) + " />",
                "  </a>",
            ])
        lines.append("</div>")
        replacement = "\n".join(lines)

        group_end = group[-1][0].end()
        if next_content_needs_photo_separator(body, group_end, group[0][0].start()):
            trailing = re.match(r"[ \t\r\n]*", body[group_end:])
            whitespace_end = group_end + (trailing.end() if trailing else 0)
            replacement += "\n<p></p>\n\n"
            replacements.append((
                group[0][0].start(), whitespace_end, replacement
            ))
        else:
            replacements.append((
                group[0][0].start(), group_end, replacement
            ))

    result = body
    for start, end, replacement in reversed(replacements):
        result = result[:start] + replacement + result[end:]
    return result, len(eligible), len(groups)

def format_videos(body):
    suffixes = "|".join(VIDEO_EXTENSIONS)
    pattern = re.compile(r"(?<!!)\[([^\]]*)\]\((https?://[^)]+)\)", re.I)
    details_ranges = [
        (match.start(), match.end())
        for match in re.finditer(
            r"<details\b[^>]*>.*?</details\s*>", body, re.I | re.S
        )
    ]
    found = [
        match for match in pattern.finditer(body)
        if (re.search(r"\.(" + suffixes + r")(?:[?#]|$)", match.group(2), re.I)
            or re.match(r"\s*▶", match.group(1)))
        and not inside_ranges(match.start(), match.end(), details_ranges)
    ]
    print(f"[VIDEO DEBUG] Found links: {len(found)}")
    for index, match in enumerate(found, 1):
        print(
            f"[VIDEO DEBUG] Link {index}: title={match.group(1)!r}, "
            f"url={match.group(2)!r}, span=({match.start()}, {match.end()})"
        )

    if not found:
        print("[VIDEO DEBUG] No video links found")
        return body, 0, 0

    groups, current, previous_end = [], [], None
    for index, match in enumerate(found, 1):
        gap = body[previous_end:match.start()] if previous_end is not None else ""
        has_separator = bool(re.search(r"\r?\n[^\r\n]*\r?\n", gap))
        print(
            f"[VIDEO DEBUG] Gap before link {index}: {gap!r}; "
            f"blank_line_separator={has_separator}"
        )
        if current and has_separator:
            groups.append(current)
            print(
                f"[VIDEO DEBUG] Close group {len(groups)} "
                f"with {len(current)} link(s)"
            )
            current = []
        current.append(match)
        previous_end = match.end()
    if current:
        groups.append(current)

    print(
        f"[VIDEO DEBUG] Groups formed: {len(groups)}; "
        f"sizes={[len(group) for group in groups]}"
    )

    replacements = []
    for group in groups:
        videos = [
            '    <video src="' + html.escape(match.group(2), quote=True)
            + '" title="' + html.escape(match.group(1), quote=True) + '"></video>'
            for match in group
        ]
        block = "\n".join([
            "<details>",
            "  <summary>Смотреть видео-материалы 👀</summary>",
            "  <p></p>",
            "  <div>",
            *videos,
            "  </div>",
            "</details>",
        ])
        replacements.append((
            group[0].start(), group[-1].end(), block
        ))

    result = body
    for start, end, replacement in reversed(replacements):
        result = result[:start] + replacement + result[end:]
    return result, len(found), len(groups)

def ensure_blank_line_after_headings(body):
    lines = body.splitlines(keepends=True)
    result = []
    fence_char = None
    fence_length = 0

    for index, line in enumerate(lines):
        stripped = line.lstrip()
        fence = re.match(r"(`{3,}|~{3,})", stripped)

        if fence_char is None and fence:
            fence_char = fence.group(1)[0]
            fence_length = len(fence.group(1))
            result.append(line)
            continue

        if fence_char is not None:
            result.append(line)
            if (
                fence
                and fence.group(1)[0] == fence_char
                and len(fence.group(1)) >= fence_length
            ):
                fence_char = None
                fence_length = 0
            continue

        result.append(line)
        if re.match(r"^#{1,6}(?:[ \t]+|$)", line.rstrip("\r\n")):
            if index + 1 < len(lines) and lines[index + 1].strip():
                result.append("\n")

    return "".join(result)

def format_body(body):
    updated, image_count, image_groups = format_images(body or "")
    updated, video_count, video_groups = format_videos(updated)
    updated = ensure_blank_line_after_headings(updated)
    return updated, {
        "images": image_count,
        "image_groups": image_groups,
        "videos": video_count,
        "video_groups": video_groups,
    }

def create_change_files(token, args, create_change_file):
    selected = getdata.collect(token, args)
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
