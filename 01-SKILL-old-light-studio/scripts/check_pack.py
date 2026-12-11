#!/usr/bin/env python3
"""Validate a five-shot pack for 旧光相馆.

Usage:
  python scripts/check_pack.py examples/腌菜五镜.json
Exit code 0 = pass, 1 = errors, 2 = usage.
"""
import json
import sys

FORBIDDEN = ["暖黄", "旧木桌", "旧砖墙", "复古滤镜", "胶片调", "泛黄"]


def main(path):
    with open(path, encoding="utf-8") as f:
        shots = json.load(f)
    errors = []
    warnings = []

    if not isinstance(shots, list):
        print("ERROR: 顶层必须是 JSON 数组")
        return 1
    if len(shots) != 5:
        errors.append(f"镜数必须是 5，当前 {len(shots)}")

    ids = set()
    total = 0.0

    for i, shot in enumerate(shots, 1):
        if not isinstance(shot, dict):
            errors.append(f"第 {i} 项不是对象")
            continue

        sid = shot.get("id") or f"#{i}"
        if sid in ids:
            errors.append(f"{sid}: id 重复")
        ids.add(sid)

        prompt = shot.get("prompt", "")
        if len(prompt) < 20:
            errors.append(f"{sid}: prompt 太短")
        if len(prompt) > 600:
            warnings.append(f"{sid}: prompt 超过 600 字，可能被截断")

        if shot.get("size") != "9:16":
            errors.append(f"{sid}: size 必须是 9:16")

        dur = shot.get("edit_duration", shot.get("duration", 0))
        try:
            dur = float(dur)
        except (TypeError, ValueError):
            errors.append(f"{sid}: duration 不是数字")
            dur = 0
        if not (2.5 <= dur <= 10):
            errors.append(f"{sid}: duration 必须在 2.5–10 秒")
        total += dur

        out = shot.get("out", "")
        if not out.endswith(".mp4"):
            errors.append(f"{sid}: out 必须以 .mp4 结尾")

        for word in FORBIDDEN:
            if word in prompt:
                errors.append(f"{sid}: prompt 含禁用词「{word}」")

        if "正脸" in prompt and "不拍正脸" not in prompt and "不露正脸" not in prompt:
            warnings.append(f"{sid}: 提到正脸，确认是否需要改")

    if abs(total - 30.0) > 0.6:
        warnings.append(f"总时长 {total:.1f}s，不等于 30.0s；单条统一 30 秒（5 镜 × 6.1s 毛片 30.5s）")

    if errors:
        print("FAIL")
        for item in errors:
            print(" -", item)
        for item in warnings:
            print(" WARN:", item)
        return 1

    print(f"PASS: {len(shots)} 镜，总 {total:.1f}s")
    for item in warnings:
        print(" WARN:", item)
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("用法: python scripts/check_pack.py <五镜清单.json>")
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
