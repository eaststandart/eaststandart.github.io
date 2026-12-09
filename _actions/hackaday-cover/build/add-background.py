#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  hackaday-cover.py
@about   Модуль обработки фоновых областей обложки Hackaday.
@purpose Принимает базовый коллаж 1950x700 px, заменяет верхнюю и нижнюю фоновые области изображением мастерской из assets/background/bkg2.jpg, сохраняя центральную полосу фотографий без изменений.
@author  TechLab
@version 1.4.0

Запуск из корня репозитория:
    python _actions/hackaday-cover/build/add-background.py

Требуется:
    python -m pip install pillow

Вход:
    hackaday-cover-1950x700.png

Выход:
    output/hackaday-cover-1950x700-bkg2-test.png

Центральная полоса с фотографиями остаётся неизменной; верхняя и нижняя
области заполняются размытым фоном из bkg2.jpg.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parents[1]
ASSETS_DIR = ROOT / "assets"
SOURCE = ROOT / "output" / "hackaday-cover-1950x700.png"
OUTPUT = ROOT / "output" / "hackaday-cover-1950x700-bkg2-test.png"
WORKSHOP_SOURCE = ASSETS_DIR / "background" / "bkg2.jpg"

WIDTH, HEIGHT = 1950, 700
PHOTO_TOP = 126
PHOTO_BOTTOM = 574

# Геометрия пяти диагональных панелей, соответствующая исходной сборке.
TOP_X = [0, 474, 864, 1254, 1646, 1950]
BOTTOM_X = [0, 362, 753, 1142, 1532, 1950]

# Умеренные параметры: не пытаться искусственно менять внешний вид объектов.
COLOR_FACTOR = 1.10
CONTRAST_FACTOR = 1.035
SHARPNESS_FACTOR = 1.22
UNSHARP_RADIUS = 1.1
UNSHARP_PERCENT = 55
UNSHARP_THRESHOLD = 4

BACKGROUND_SAMPLE_HEIGHT = 26
BACKGROUND_BLUR = 3
BACKGROUND_BRIGHTNESS = 0.84
DIVIDER_COLOR = (247, 247, 244)
DIVIDER_WIDTH = 8


def make_top_mask(panel_width: int, x0: int, lt: int, rt: int,
                  lb: int, rb: int) -> Image.Image:
    """Создаёт маску верхнего фонового участка с диагональными краями."""
    mask = Image.new("L", (panel_width, HEIGHT), 0)
    draw = ImageDraw.Draw(mask)

    left_edge = lt + (lb - lt) * PHOTO_TOP / HEIGHT
    right_edge = rt + (rb - rt) * PHOTO_TOP / HEIGHT

    draw.polygon(
        [
            (lt - x0, 0),
            (rt - x0, 0),
            (right_edge - x0, PHOTO_TOP),
            (left_edge - x0, PHOTO_TOP),
        ],
        fill=255,
    )
    return mask


def make_bottom_mask(panel_width: int, x0: int, lt: int, rt: int,
                     lb: int, rb: int) -> Image.Image:
    """Создаёт маску нижнего фонового участка с диагональными краями."""
    mask = Image.new("L", (panel_width, HEIGHT), 0)
    draw = ImageDraw.Draw(mask)

    left_edge = lt + (lb - lt) * PHOTO_BOTTOM / HEIGHT
    right_edge = rt + (rb - rt) * PHOTO_BOTTOM / HEIGHT

    draw.polygon(
        [
            (left_edge - x0, PHOTO_BOTTOM),
            (right_edge - x0, PHOTO_BOTTOM),
            (rb - x0, HEIGHT - 1),
            (lb - x0, HEIGHT - 1),
        ],
        fill=255,
    )
    return mask


def main() -> None:
    if not SOURCE.is_file():
        raise FileNotFoundError(
            f"Не найден исходный файл: {SOURCE}\n"
            "Проверьте наличие исходного PNG в папке output."
        )

    with Image.open(SOURCE) as opened:
        original = opened.convert("RGB")

    if original.size != (WIDTH, HEIGHT):
        raise ValueError(
            f"Ожидался размер {WIDTH}x{HEIGHT}, получен "
            f"{original.width}x{original.height}"
        )

    if not WORKSHOP_SOURCE.is_file():
        raise FileNotFoundError(f"Не найден общий фон: {WORKSHOP_SOURCE}")

    with Image.open(WORKSHOP_SOURCE) as opened:
        workshop = ImageOps.exif_transpose(opened).convert("RGB")

    result = original.copy()

    # Общий фон из bkg2.jpg используется только сверху и снизу.
    # Центральная полоса с пятью фотографиями остаётся пиксельно неизменной.
    # Используем всё изображение bkg2.jpg без обрезки половины.
    workshop_fill = ImageOps.fit(
        workshop,
        (WIDTH, HEIGHT),
        method=Image.Resampling.LANCZOS,
        centering=(0.5, 0.5),
    ).filter(ImageFilter.GaussianBlur(BACKGROUND_BLUR))
    workshop_fill = ImageEnhance.Brightness(workshop_fill).enhance(0.72)
    workshop_fill = ImageEnhance.Color(workshop_fill).enhance(0.82)

    top_background = workshop_fill.crop((0, 0, WIDTH, PHOTO_TOP))
    bottom_background = workshop_fill.crop((0, PHOTO_BOTTOM, WIDTH, HEIGHT))

    top_mask = Image.new("L", (WIDTH, HEIGHT), 0)
    bottom_mask = Image.new("L", (WIDTH, HEIGHT), 0)
    top_draw = ImageDraw.Draw(top_mask)
    bottom_draw = ImageDraw.Draw(bottom_mask)

    for index in range(5):
        lt, rt = TOP_X[index], TOP_X[index + 1]
        lb, rb = BOTTOM_X[index], BOTTOM_X[index + 1]

        top_left = lt + (lb - lt) * PHOTO_TOP / HEIGHT
        top_right = rt + (rb - rt) * PHOTO_TOP / HEIGHT
        top_draw.polygon(
            [(lt, 0), (rt, 0), (top_right, PHOTO_TOP), (top_left, PHOTO_TOP)],
            fill=255,
        )

        bottom_left = lt + (lb - lt) * PHOTO_BOTTOM / HEIGHT
        bottom_right = rt + (rb - rt) * PHOTO_BOTTOM / HEIGHT
        bottom_draw.polygon(
            [
                (bottom_left, PHOTO_BOTTOM),
                (bottom_right, PHOTO_BOTTOM),
                (rb, HEIGHT - 1),
                (lb, HEIGHT - 1),
            ],
            fill=255,
        )

    top_layer = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
    top_layer.paste(top_background, (0, 0))
    result.paste(top_layer, (0, 0), top_mask)

    bottom_layer = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
    bottom_layer.paste(bottom_background, (0, PHOTO_BOTTOM))
    result.paste(bottom_layer, (0, 0), bottom_mask)

    # Восстановление белых диагональных разделителей поверх нового фона.
    draw = ImageDraw.Draw(result)
    for index in range(1, 5):
        draw.line(
            (
                TOP_X[index],
                0,
                BOTTOM_X[index],
                HEIGHT - 1,
            ),
            fill=DIVIDER_COLOR,
            width=DIVIDER_WIDTH,
        )

    result.save(OUTPUT, "PNG", optimize=True)
    print(
        f"[hackaday-cover] Готово: {OUTPUT.name} "
        f"({WIDTH}x{HEIGHT})"
    )


if __name__ == "__main__":
    main()
