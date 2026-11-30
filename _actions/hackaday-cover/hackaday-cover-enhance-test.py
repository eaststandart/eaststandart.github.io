#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  hackaday-cover-enhance-test.py
@about   Изолированный тест более живого фона и цветопередачи обложки Hackaday.
@purpose Повторно формирует только верхние и нижние фоновые области из bkg2.jpg,
         усиливает цвет и локальный контраст фотографий без изменения геометрии.
@author  TechLab
@version 2.1.0

Исходный коллаж и фотографии не изменяются.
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
WORKSHOP_SOURCE = IMG_DIR / "bkg2.jpg"

WIDTH, HEIGHT = 1950, 700
PHOTO_TOP, PHOTO_BOTTOM = 126, 574
TOP_X = [0, 474, 864, 1254, 1646, 1950]
BOTTOM_X = [0, 362, 753, 1142, 1532, 1950]
BACKGROUND_BLUR = 3
DIVIDER_COLOR = (247, 247, 244)
DIVIDER_WIDTH = 8

# Сравниваем два уровня яркости и насыщенности фоновых полос.
VARIANTS = {
    "lively": {
        "background_brightness": 0.88,
        "background_color": 1.04,
        "background_contrast": 1.06,
        "photo_color": 1.10,
        "photo_contrast": 1.045,
        "photo_brightness": 1.015,
        "photo_sharpness": 1.08,
    },
    "lively-plus": {
        "background_brightness": 0.96,
        "background_color": 1.12,
        "background_contrast": 1.09,
        "photo_color": 1.15,
        "photo_contrast": 1.06,
        "photo_brightness": 1.02,
        "photo_sharpness": 1.10,
    },
}


def make_masks():
    top_mask = Image.new("L", (WIDTH, HEIGHT), 0)
    bottom_mask = Image.new("L", (WIDTH, HEIGHT), 0)
    photo_mask = Image.new("L", (WIDTH, HEIGHT), 0)
    top_draw = ImageDraw.Draw(top_mask)
    bottom_draw = ImageDraw.Draw(bottom_mask)
    photo_draw = ImageDraw.Draw(photo_mask)

    for index in range(5):
        lt, rt = TOP_X[index], TOP_X[index + 1]
        lb, rb = BOTTOM_X[index], BOTTOM_X[index + 1]

        top_left = lt + (lb - lt) * PHOTO_TOP / HEIGHT
        top_right = rt + (rb - rt) * PHOTO_TOP / HEIGHT
        bottom_left = lt + (lb - lt) * PHOTO_BOTTOM / HEIGHT
        bottom_right = rt + (rb - rt) * PHOTO_BOTTOM / HEIGHT

        top_draw.polygon(
            [(lt, 0), (rt, 0), (top_right, PHOTO_TOP), (top_left, PHOTO_TOP)],
            fill=255,
        )
        bottom_draw.polygon(
            [(bottom_left, PHOTO_BOTTOM), (bottom_right, PHOTO_BOTTOM),
             (rb, HEIGHT - 1), (lb, HEIGHT - 1)],
            fill=255,
        )
        photo_draw.polygon(
            [(top_left, PHOTO_TOP), (top_right, PHOTO_TOP),
             (bottom_right, PHOTO_BOTTOM), (bottom_left, PHOTO_BOTTOM)],
            fill=255,
        )

    return top_mask, bottom_mask, photo_mask


def grade_photos(image, settings):
    layer = ImageEnhance.Brightness(image).enhance(settings["photo_brightness"])
    layer = ImageEnhance.Color(layer).enhance(settings["photo_color"])
    layer = ImageEnhance.Contrast(layer).enhance(settings["photo_contrast"])
    layer = ImageEnhance.Sharpness(layer).enhance(settings["photo_sharpness"])
    detail = layer.filter(ImageFilter.UnsharpMask(radius=1.5, percent=28, threshold=4))
    return Image.blend(layer, detail, 0.18)


def build_variant(original, workshop, masks, settings):
    top_mask, bottom_mask, photo_mask = masks
    result = original.copy()

    # Используем ту же геометрию и тот же кадр bkg2.jpg, что и в основном сборщике.
    fill = ImageOps.fit(
        workshop, (WIDTH, HEIGHT),
        method=Image.Resampling.LANCZOS,
        centering=(0.5, 0.5),
    ).filter(ImageFilter.GaussianBlur(BACKGROUND_BLUR))
    fill = ImageEnhance.Brightness(fill).enhance(settings["background_brightness"])
    fill = ImageEnhance.Color(fill).enhance(settings["background_color"])
    fill = ImageEnhance.Contrast(fill).enhance(settings["background_contrast"])

    top_layer = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
    top_layer.paste(fill.crop((0, 0, WIDTH, PHOTO_TOP)), (0, 0))
    result.paste(top_layer, (0, 0), top_mask)

    bottom_layer = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
    bottom_layer.paste(fill.crop((0, PHOTO_BOTTOM, WIDTH, HEIGHT)), (0, PHOTO_BOTTOM))
    result.paste(bottom_layer, (0, 0), bottom_mask)

    # Цветокоррекция применяется только к центральной полосе фотографий.
    photo_layer = grade_photos(result, settings)
    result.paste(photo_layer, (0, 0), photo_mask)

    # Разделители остаются поверх фоновых полос.
    draw = ImageDraw.Draw(result)
    for index in range(1, 5):
        draw.line((TOP_X[index], 0, BOTTOM_X[index], HEIGHT - 1),
                  fill=DIVIDER_COLOR, width=DIVIDER_WIDTH)
    return result


def main():
    for path in (SOURCE, REFERENCE, WORKSHOP_SOURCE):
        if not path.is_file():
            raise FileNotFoundError(f"Не найден обязательный файл: {path}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(REFERENCE, OUTPUT_DIR / "hackaday-cover-1900x800-reference.png")
    shutil.copy2(SOURCE, OUTPUT_DIR / "hackaday-cover-current-original.png")

    with Image.open(SOURCE) as opened:
        original = ImageOps.exif_transpose(opened).convert("RGB")
    with Image.open(WORKSHOP_SOURCE) as opened:
        workshop = ImageOps.exif_transpose(opened).convert("RGB")

    if original.size != (WIDTH, HEIGHT):
        raise ValueError(f"Ожидался размер {WIDTH}x{HEIGHT}, получен {original.size}")

    masks = make_masks()
    results = []
    for name, settings in VARIANTS.items():
        result = build_variant(original, workshop, masks, settings)
        target = OUTPUT_DIR / f"hackaday-cover-{name}-1950x700.png"
        result.save(target, "PNG", optimize=True)
        results.append((name, result))
        print(f"[hackaday-cover-enhance-test] variant={name} saved={target}")

    thumb_w = 975
    thumb_h = round(HEIGHT * thumb_w / WIDTH)
    header = 36
    sheet = Image.new("RGB", (thumb_w * 2, (thumb_h + header) * 2), "white")
    draw = ImageDraw.Draw(sheet)
    panels = [("original", original)] + results
    for index, (name, image) in enumerate(panels):
        x = (index % 2) * thumb_w
        y = (index // 2) * (thumb_h + header)
        draw.text((x + 12, y + 10), name.upper(), fill=(20, 20, 20))
        sheet.paste(image.resize((thumb_w, thumb_h), Image.Resampling.LANCZOS),
                    (x, y + header))

    comparison = OUTPUT_DIR / "hackaday-cover-color-comparison.jpg"
    sheet.save(comparison, "JPEG", quality=96, optimize=True)
    print(f"[hackaday-cover-enhance-test] comparison={comparison}")


if __name__ == "__main__":
    main()
