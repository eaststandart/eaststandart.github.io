#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  dee_format_markdown.py
@about   Анализ и преобразование содержимого комментариев GitHub Discussions.
@purpose Обрабатывает Markdown, HTML, изображения и видеоссылки, формируя предлагаемое содержимое.
@author  EastLab
@version 1.0.0
"""

import re
import dee_format_getdata as getdata

FormatError = getdata.FormatError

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
        if current and gap and not gap.isspace():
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
    if not found:
        return body, 0, 0

    groups, current, previous_end = [], [], None
    for match in found:
        gap = body[previous_end:match.start()] if previous_end is not None else ""
        if current and gap and not gap.isspace():
            groups.append(current)
            current = []
        current.append(match)
        previous_end = match.end()
    if current:
        groups.append(current)

    replacements = []
    for group in groups:
        links = "\n\n".join(
            f"[{match.group(1)}]({match.group(2)})" for match in group
        )
        block = "\n".join([
            "<details>",
            "  <summary>Смотреть видео-материалы 👀</summary>",
            "  <p></p>",
            "",
            "  <div>",
            "",
            "  " + links.replace("\n\n", "\n\n  "),
            "",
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

    targets = set(args.target_comment) if args.target_comment else None
    excluded_comments = set(getattr(args, "excluded_comments", set()))
    excluded_discussions = set(getattr(args, "excluded_discussions", set()))
    ignored_targets = set()
    ignored_selected_comment = False
    if targets is not None:
        ignored_targets.update(pair for pair in targets if pair[1] in excluded_comments)
        ignored_targets.update(pair for pair in targets if pair[0] in excluded_discussions)
        numbers = sorted({number for number, _ in targets})
        selected_discussions = [{"number": number} for number in numbers]
    elif args.discussion:
        selected_discussions = [{"number": args.discussion}]
    else:
        selected_discussions = list(discussions(token))

    result, seen = [], set()
    for discussion in selected_discussions:
        number = discussion["number"]
        if number in excluded_discussions:
            if args.comment_id is not None:
                ignored_selected_comment = True
            continue
        for comment in comments(token, number):
            nodes = [comment]
            if comment.get("id"):
                nodes.extend(replies(token, comment["id"]))
            for node in nodes:
                cid = node.get("databaseId")
                key = (number, cid)
                if cid in excluded_comments:
                    if targets is not None and key in targets:
                        ignored_targets.add(key)
                    if args.comment_id is not None and cid == args.comment_id:
                        ignored_selected_comment = True
                    continue
                if targets is not None and key not in targets:
                    continue
                if args.comment_id is not None and cid != args.comment_id:
                    continue
                if key in seen:
                    continue
                seen.add(key)
                result.append({
                    "number": number,
                    "title": discussion.get("title", ""),
                    "node_id": node.get("id"),
                    "id": cid,
                    "url": node.get("url", ""),
                    "created_at": node.get("createdAt", ""),
                    "body": node.get("body") or "",
                })

    missing_targets = targets - seen - ignored_targets if targets is not None else set()
    if missing_targets:
        missing = ", ".join(
            f"#{number}/{cid}" for number, cid in sorted(missing_targets)
        )
        raise FormatError(f"Target comments not found: {missing}")
    if args.comment_id is not None and not result and not ignored_selected_comment:
        raise FormatError(f"Comment ID {args.comment_id} was not found.")
    return result

    text = value or ""
    runs = [len(match.group(0)) for match in re.finditer(r"`+", text)]
    fence = "`" * max(3, (max(runs) + 1) if runs else 3)
    return fence + "markdown\n" + text + "\n" + fence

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
