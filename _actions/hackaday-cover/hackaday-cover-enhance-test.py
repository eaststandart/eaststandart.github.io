#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  hackaday-cover-enhance-test.py
@about   Изолированный тест цветокоррекции готовой обложки Hackaday.
@purpose Сохраняет геометрию коллажа и проверяет более живую цветопередачу
         с ориентиром на img-cover/hackaday-cover-1900x800.png.
@author  TechLab
@version 1.9.0

Запуск из корня репозитория:
    python _actions/hackaday-cover/hackaday-cover-enhance-test.py

Исходные изображения и рабочая обложка не изменяются.
Результаты записываются только в _actions/hackaday-cover/enhance-test/.
"""

from pathlib import Path
import shutil

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parents[2]
IMG_DIR = ROOT / "_actions" / "hackaday-cover" / "img-cover"
OUTPUT_DIR = ROOT / "_actions" / "hackaday-cover" / "enhance-test"

SOURCE = IMG_DIR / "hackaday-cover-1950x700-bkg2-test.png"
REFERENCE = IMG_DIR / "hackaday-cover-1900x800.png"

# Настройки цветокоррекции всей готовой композиции.
# Не меняют кадрирование, фон, расположение или разделители.
LEVELS = {
    "natural": {
        "brightness": 1.015, "color": 1.12, "vibrance": 0.12,
        "contrast": 1.055, "sharpness": 1.08, "local_contrast": 0.0,
    },
    "balanced": {
        "brightness": 1.02, "color": 1.19, "vibrance": 0.20,
        "contrast": 1.075, "sharpness": 1.12, "local_contrast": 0.12,
    },
    "lively": {
        "brightness": 1.025, "color": 1.27, "vibrance": 0.30,
        "contrast": 1.095, "sharpness": 1.16, "local_contrast": 0.18,
    },
}


def add_vibrance(image: Image.Image, amount: float) -> Image.Image:
    """Усиливает приглушённые оттенки сильнее уже насыщенных."""
    hsv = image.convert("HSV")
    hue, saturation, value = hsv.split()
    saturation = saturation.point(
        lambda s: min(255, round(s + (255 - s) * amount * (s / 255)))
    )
    return Image.merge("HSV", (hue, saturation, value)).convert("RGB")


def grade(image: Image.Image, settings: dict) -> Image.Image:
    result = ImageEnhance.Brightness(image).enhance(settings["brightness"])
    result = ImageEnhance.Color(result).enhance(settings["color"])
    result = add_vibrance(result, settings["vibrance"])
    result = ImageEnhance.Contrast(result).enhance(settings["contrast"])
    result = ImageEnhance.Sharpness(result).enhance(settings["sharpness"])

    # Лёгкое повышение локального контраста без изменения контуров и геометрии.
    amount = settings["local_contrast"]
    if amount:
        detail = result.filter(ImageFilter.UnsharpMask(
            radius=2.2, percent=38, threshold=4
        ))
        result = Image.blend(result, detail, amount)

    return result


def main() -> None:
    if not SOURCE.is_file():
        raise FileNotFoundError(f"Не найден исходный коллаж: {SOURCE}")
    if not REFERENCE.is_file():
        raise FileNotFoundError(f"Не найден эталонный коллаж: {REFERENCE}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(REFERENCE, OUTPUT_DIR / "hackaday-cover-1900x800-reference.png")
    shutil.copy2(SOURCE, OUTPUT_DIR / "hackaday-cover-current-original.png")

    with Image.open(SOURCE) as opened:
        original = ImageOps.exif_transpose(opened).convert("RGB")

    if original.size != (1950, 700):
        raise ValueError(f"Ожидался размер 1950x700, получен {original.size}")

    results = []
    for name, settings in LEVELS.items():
        result = grade(original, settings)
        target = OUTPUT_DIR / f"hackaday-cover-{name}-1950x700.png"
        result.save(target, "PNG", optimize=True)
        results.append((name, result))
        print(f"[hackaday-cover-enhance-test] level={name} saved={target}")

    thumb_w = 975
    thumb_h = round(original.height * thumb_w / original.width)
    header = 36
    sheet = Image.new("RGB", (thumb_w * 2, (thumb_h + header) * 2), "white")
    draw = ImageDraw.Draw(sheet)

    panels = [("original", original)] + results
    for index, (name, image) in enumerate(panels):
        x = (index % 2) * thumb_w
        y = (index // 2) * (thumb_h + header)
        draw.text((x + 12, y + 10), name.upper(), fill=(20, 20, 20))
        sheet.paste(
            image.resize((thumb_w, thumb_h), Image.Resampling.LANCZOS),
            (x, y + header),
        )

    comparison = OUTPUT_DIR / "hackaday-cover-color-comparison.jpg"
    sheet.save(comparison, "JPEG", quality=95, optimize=True)
    print(f"[hackaday-cover-enhance-test] comparison={comparison}")


if __name__ == "__main__":
    main()
