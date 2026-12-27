#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Диспетчер режима Editor format."""

import argparse
import json
import os
import sys

from de_editor import EditorError, run_format


def main():
    parser = argparse.ArgumentParser(description="Format GitHub Discussions comments.")
    parser.add_argument("--group", choices=["editor"], required=True)
    parser.add_argument("--mode", choices=["format"], required=True)
    parser.add_argument("--teacher", required=True)
    parser.add_argument("--scope", choices=["targets", "custom"], default="targets")
    parser.add_argument("--discussion-number")
    parser.add_argument("--comment-id")
    parser.add_argument("--timestamp", type=int, required=True)
    args = parser.parse_args()
    parameters = {"scope": args.scope}
    if args.discussion_number is not None:
        parameters["discussion_number"] = args.discussion_number
    if args.comment_id is not None:
        parameters["comment_id"] = args.comment_id
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    try:
        result = run_format(args.teacher, token, parameters, args.timestamp)
    except EditorError as error:
        print(f"[de_editor_dispatcher] {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
