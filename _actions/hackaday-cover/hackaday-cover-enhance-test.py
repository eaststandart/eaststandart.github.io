#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  hackaday-cover-enhance-test.py
@about   Изолированный тест цветокоррекции фотографий и фоновых полос шапки Hackaday.
@purpose Сравнивает исходную обработку с двумя вариантами усиления цвета и плавного смешивания фона.
@author  TechLab
@version 1.0.0

Запуск из корня репозитория:
    python _actions/hackaday-cover/hackaday-cover-enhance-test.py

Зависимость:
    python -m pip install pillow

Исходники не изменяются. Результаты записываются только в
_actions/hackaday-cover/enhance-test/.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parents[2]
IMG_DIR = ROOT / "_actions" / "hackaday-cover" / "img-cover"
OUTPUT_DIR = ROOT / "_actions" / "hackaday-cover" / "enhance-test"

WIDTH, HEIGHT = 1950, 700
PHOTO_HEIGHT = 448
PHOTO_TOP = (HEIGHT - PHOTO_HEIGHT) // 2
PHOTO_BOTTOM = PHOTO_TOP + PHOTO_HEIGHT
BACKGROUND_BLUR = 26
DIVIDER = (248, 248, 246)
DIVIDER_WIDTH = 8

PANELS = [
    ("sputnik-1-01.webp", (0.60, 0.52)),
    ("elektronnyj-organ-02.webp", (0.53, 0.52)),
    ("pano-uslovnye-oboznachaniya-01.webp", (0.50, 0.50)),
    ("metronom-signalnyj-21.webp", (0.50, 0.50)),
    ("detektor-pereliva-09.webp", (0.50, 0.50)),
]
TOP = [round(x * WIDTH / 1400) for x in [0, 340, 620, 900, 1180, 1400]]
BOTTOM = [round(x * WIDTH / 1400) for x in [0, 260, 540, 820, 1100, 1400]]


def enhance_photo(image: Image.Image, level: str) -> Image.Image:
    """Корректирует тон и цвет без генеративного изменения содержимого."""
    if level == "reference":
        image = ImageEnhance.Color(image).enhance(1.04)
        image = ImageEnhance.Contrast(image).enhance(1.06)
        return image.filter(ImageFilter.UnsharpMask(radius=1.0, percent=55, threshold=3))

    if level == "balanced":
        color, contrast, brightness, sharpness = 1.12, 1.09, 1.035, 1.12
        gamma = 0.96
    else:
        color, contrast, brightness, sharpness = 1.19, 1.13, 1.055, 1.18
        gamma = 0.93

    # Мягкое поднятие теней с сохранением светлых областей.
    lut = [round(255 * (value / 255) ** gamma) for value in range(256)]
    image = image.point(lut * 3)
    image = ImageEnhance.Brightness(image).enhance(brightness)
    image = ImageEnhance.Color(image).enhance(color)
    image = ImageEnhance.Contrast(image).enhance(contrast)
    image = ImageEnhance.Sharpness(image).enhance(sharpness)
    return image.filter(ImageFilter.UnsharpMask(radius=1.0, percent=48, threshold=4))


def make_base(level: str) -> Image.Image:
    """Собирает пять панелей по текущей геометрии, не меняя кадрирование."""
    canvas = Image.new("RGB", (WIDTH, HEIGHT), (30, 34, 36))

    for index, (filename, centering) in enumerate(PANELS):
        source_path = IMG_DIR / filename
        if not source_path.is_file():
            raise FileNotFoundError(f"Не найден исходник: {source_path}")

        with Image.open(source_path) as opened:
            source = ImageOps.exif_transpose(opened).convert("RGB")
        source = enhance_photo(source, level)

        left_top, right_top = TOP[index], TOP[index + 1]
        left_bottom, right_bottom = BOTTOM[index], BOTTOM[index + 1]
        x0 = min(left_top, left_bottom)
        x1 = max(right_top, right_bottom)
        panel_width = x1 - x0

        background = ImageOps.fit(
            source,
            (panel_width, HEIGHT),
            method=Image.Resampling.LANCZOS,
            centering=centering,
        ).filter(ImageFilter.GaussianBlur(BACKGROUND_BLUR))
        canvas.paste(background, (x0, 0))

        photo = ImageOps.fit(
            source,
            (panel_width, PHOTO_HEIGHT),
            method=Image.Resampling.LANCZOS,
            centering=centering,
        )

        def edge(top_x: int, bottom_x: int, y: int) -> float:
            return top_x + (bottom_x - top_x) * y / HEIGHT

        mask = Image.new("L", (panel_width, PHOTO_HEIGHT), 0)
        draw = ImageDraw.Draw(mask)
        draw.polygon(
            [
                (edge(left_top, left_bottom, PHOTO_TOP) - x0, 0),
                (edge(right_top, right_bottom, PHOTO_TOP) - x0, 0),
                (edge(right_top, right_bottom, PHOTO_BOTTOM) - x0, PHOTO_HEIGHT - 1),
                (edge(left_top, left_bottom, PHOTO_BOTTOM) - x0, PHOTO_HEIGHT - 1),
            ],
            fill=255,
        )
        canvas.paste(photo, (x0, PHOTO_TOP), mask)

    draw = ImageDraw.Draw(canvas)
    for index in range(1, 5):
        draw.line(
            (TOP[index], 0, BOTTOM[index], HEIGHT - 1),
            fill=DIVIDER,
            width=DIVIDER_WIDTH,
        )
    return canvas


def make_background(level: str) -> Image.Image:
    source_path = IMG_DIR / "bkg2.jpg"
    if not source_path.is_file():
        raise FileNotFoundError(f"Не найден фон: {source_path}")
    with Image.open(source_path) as opened:
        source = ImageOps.exif_transpose(opened).convert("RGB")

    background = ImageOps.fit(
        source,
        (WIDTH, HEIGHT),
        method=Image.Resampling.LANCZOS,
        centering=(0.5, 0.5),
    )
    if level == "reference":
        background = ImageEnhance.Brightness(background).enhance(0.72)
        background = ImageEnhance.Color(background).enhance(0.82)
        feather = 0
    elif level == "balanced":
        background = ImageEnhance.Brightness(background).enhance(0.94)
        background = ImageEnhance.Color(background).enhance(1.12)
        background = ImageEnhance.Contrast(background).enhance(1.07)
        feather = 24
    else:
        background = ImageEnhance.Brightness(background).enhance(1.00)
        background = ImageEnhance.Color(background).enhance(1.20)
        background = ImageEnhance.Contrast(background).enhance(1.10)
        feather = 34

    background = background.filter(ImageFilter.GaussianBlur(3))
    return background, feather


def make_masks(feather: int) -> tuple[Image.Image, Image.Image]:
    top_mask = Image.new("L", (WIDTH, HEIGHT), 0)
    bottom_mask = Image.new("L", (WIDTH, HEIGHT), 0)
    top_draw = ImageDraw.Draw(top_mask)
    bottom_draw = ImageDraw.Draw(bottom_mask)

    for index in range(5):
        lt, rt = TOP[index], TOP[index + 1]
        lb, rb = BOTTOM[index], BOTTOM[index + 1]
        top_left = lt + (lb - lt) * PHOTO_TOP / HEIGHT
        top_right = rt + (rb - rt) * PHOTO_TOP / HEIGHT
        bottom_left = lt + (lb - lt) * PHOTO_BOTTOM / HEIGHT
        bottom_right = rt + (rb - rt) * PHOTO_BOTTOM / HEIGHT

        top_draw.polygon(
            [(lt, 0), (rt, 0), (top_right, PHOTO_TOP), (top_left, PHOTO_TOP)],
            fill=255,
        )
        bottom_draw.polygon(
            [
                (bottom_left, PHOTO_BOTTOM),
                (bottom_right, PHOTO_BOTTOM),
                (rb, HEIGHT - 1),
                (lb, HEIGHT - 1),
            ],
            fill=255,
        )

    if feather:
        top_mask = top_mask.filter(ImageFilter.GaussianBlur(feather))
        bottom_mask = bottom_mask.filter(ImageFilter.GaussianBlur(feather))
    return top_mask, bottom_mask


def compose(level: str) -> Image.Image:
    result = make_base(level)
    background, feather = make_background(level)
    top_mask, bottom_mask = make_masks(feather)

    # Смешиваем фон с исходной композицией мягкой маской.
    result = Image.composite(background, result, top_mask)
    result = Image.composite(background, result, bottom_mask)

    # Диагональные разделители возвращаются поверх фоновых слоёв.
    draw = ImageDraw.Draw(result)
    for index in range(1, 5):
        draw.line(
            (TOP[index], 0, BOTTOM[index], HEIGHT - 1),
            fill=DIVIDER,
            width=DIVIDER_WIDTH,
        )
    return result


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    levels = ("reference", "balanced", "vivid")
    results = []

    for level in levels:
        result = compose(level)
        output_path = OUTPUT_DIR / f"hackaday-cover-{level}-1950x700.png"
        result.save(output_path, "PNG", optimize=True)
        results.append((level, result))
        print(f"[hackaday-cover-enhance-test] saved={output_path} size={result.size}")

    # Контактный лист для сравнения всех трёх вариантов в одинаковом масштабе.
    thumb_width = 1170
    thumb_height = round(HEIGHT * thumb_width / WIDTH)
    header = 44
    sheet = Image.new("RGB", (thumb_width * len(results), thumb_height + header), "white")
    draw = ImageDraw.Draw(sheet)

    for index, (level, result) in enumerate(results):
        thumb = result.resize((thumb_width, thumb_height), Image.Resampling.LANCZOS)
        x = index * thumb_width
        sheet.paste(thumb, (x, header))
        draw.text((x + 16, 14), level.upper(), fill=(20, 20, 20))

    comparison = OUTPUT_DIR / "hackaday-cover-enhance-comparison.jpg"
    sheet.save(comparison, "JPEG", quality=94, optimize=True)
    print(f"[hackaday-cover-enhance-test] comparison={comparison}")


if __name__ == "__main__":
    main()
