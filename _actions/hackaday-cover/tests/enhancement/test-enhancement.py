#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  hackaday-cover-enhance-test.py
@about   Изолированный тест более живой цветопередачи фона фотографий Hackaday.
@purpose Усиливает цвет и светлые полутона малодетализированных фоновых областей,
         сохраняя контрастные контуры предметов и исходную геометрию коллажа.
@author  TechLab
@version 2.2.0

Исходный коллаж и фотографии не изменяются.
Результаты записываются только в _actions/hackaday-cover/tests/enhancement/results/.
"""

from pathlib import Path
import shutil

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parents[4]
BASE_DIR = ROOT / "_actions" / "hackaday-cover"
ASSETS_DIR = BASE_DIR / "assets"
OUTPUT_DIR = BASE_DIR / "tests" / "enhancement" / "results"

SOURCE = BASE_DIR / "output" / "hackaday-cover-1950x700-bkg2-test.png"
REFERENCE = ASSETS_DIR / "reference" / "hackaday-cover-1900x800.png"
WORKSHOP_SOURCE = ASSETS_DIR / "background" / "bkg2.jpg"

WIDTH, HEIGHT = 1950, 700
PHOTO_TOP, PHOTO_BOTTOM = 126, 574
TOP_X = [0, 474, 864, 1254, 1646, 1950]
BOTTOM_X = [0, 362, 753, 1142, 1532, 1950]
BACKGROUND_BLUR = 3
DIVIDER_COLOR = (247, 247, 244)
DIVIDER_WIDTH = 8

VARIANTS = {
    "shelf-vivid": {
        "background_brightness": 1.10,
        "background_color": 1.28,
        "background_contrast": 1.10,
        "photo_color": 1.08,
        "photo_contrast": 1.04,
        "photo_brightness": 1.015,
        "photo_sharpness": 1.08,
        "edge_protection": 1.00,
        "shelf_brightness": 1.12,
        "shelf_color": 1.32,
        "shelf_contrast": 1.10,
    },
    "shelf-vivid-plus": {
        "background_brightness": 1.14,
        "background_color": 1.38,
        "background_contrast": 1.13,
        "photo_color": 1.10,
        "photo_contrast": 1.05,
        "photo_brightness": 1.02,
        "photo_sharpness": 1.10,
        "edge_protection": 1.00,
        "shelf_brightness": 1.18,
        "shelf_color": 1.45,
        "shelf_contrast": 1.14,
    },
}


def make_masks():
    top_mask = Image.new("L", (WIDTH, HEIGHT), 0)
    bottom_mask = Image.new("L", (WIDTH, HEIGHT), 0)
    photo_mask = Image.new("L", (WIDTH, HEIGHT), 0)
    top_draw, bottom_draw, photo_draw = (
        ImageDraw.Draw(top_mask), ImageDraw.Draw(bottom_mask),
        ImageDraw.Draw(photo_mask)
    )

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
             (rb, HEIGHT - 1), (lb, HEIGHT - 1)], fill=255
        )
        photo_draw.polygon(
            [(top_left, PHOTO_TOP), (top_right, PHOTO_TOP),
             (bottom_right, PHOTO_BOTTOM), (bottom_left, PHOTO_BOTTOM)],
            fill=255,
        )

    return top_mask, bottom_mask, photo_mask


def make_background_mask(image):
    # Низкочастотные области чаще относятся к размытому фону.
    # Контрастные границы предметов исключаются из усиления плавной маской.
    edges = image.convert("L").filter(ImageFilter.FIND_EDGES)
    edges = edges.filter(ImageFilter.GaussianBlur(2.2))
    protect = edges.point(
        lambda value: 0 if value <= 10 else
        255 if value >= 42 else int((value - 10) * 255 / 32)
    )
    background = ImageOps.invert(protect).filter(ImageFilter.GaussianBlur(1.4))
    return background


def grade_photos(image, settings):
    layer = ImageEnhance.Brightness(image).enhance(settings["photo_brightness"])
    layer = ImageEnhance.Color(layer).enhance(settings["photo_color"])
    layer = ImageEnhance.Contrast(layer).enhance(settings["photo_contrast"])
    layer = ImageEnhance.Sharpness(layer).enhance(settings["photo_sharpness"])
    detail = layer.filter(ImageFilter.UnsharpMask(radius=1.5, percent=28, threshold=4))
    return Image.blend(layer, detail, 0.18)


def grade_shelves(image, settings):
    layer = ImageEnhance.Brightness(image).enhance(settings["shelf_brightness"])
    layer = ImageEnhance.Color(layer).enhance(settings["shelf_color"])
    layer = ImageEnhance.Contrast(layer).enhance(settings["shelf_contrast"])
    return layer


def build_variant(original, workshop, masks, settings):
    top_mask, bottom_mask, photo_mask = masks
    result = original.copy()

    fill = ImageOps.fit(
        workshop, (WIDTH, HEIGHT),
        method=Image.Resampling.LANCZOS, centering=(0.5, 0.5)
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

    photo_layer = grade_photos(result, settings)
    result.paste(photo_layer, (0, 0), photo_mask)

    # Дополнительное усиление размытых областей внутри кадров;
    # маска по локальным контурам оставляет чёткие предметы менее затронутыми.
    shelf_layer = grade_shelves(result, settings)
    for index in range(5):
        panel = Image.new("L", (WIDTH, HEIGHT), 0)
        draw = ImageDraw.Draw(panel)
        lt, rt = TOP_X[index], TOP_X[index + 1]
        lb, rb = BOTTOM_X[index], BOTTOM_X[index + 1]
        left_top = lt + (lb - lt) * PHOTO_TOP / HEIGHT
        right_top = rt + (rb - rt) * PHOTO_TOP / HEIGHT
        left_bottom = lt + (lb - lt) * PHOTO_BOTTOM / HEIGHT
        right_bottom = rt + (rb - rt) * PHOTO_BOTTOM / HEIGHT
        draw.polygon(
            [(left_top, PHOTO_TOP), (right_top, PHOTO_TOP),
             (right_bottom, PHOTO_BOTTOM), (left_bottom, PHOTO_BOTTOM)],
            fill=255
        )
        local_mask = make_background_mask(result)
        local_mask = ImageChops_multiply(local_mask, panel)
        result.paste(shelf_layer, (0, 0), local_mask)

    draw = ImageDraw.Draw(result)
    for index in range(1, 5):
        draw.line((TOP_X[index], 0, BOTTOM_X[index], HEIGHT - 1),
                  fill=DIVIDER_COLOR, width=DIVIDER_WIDTH)
    return result


def ImageChops_multiply(first, second):
    from PIL import ImageChops
    return ImageChops.multiply(first, second)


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
    for index, (name, image) in enumerate([("original", original)] + results):
        x, y = (index % 2) * thumb_w, (index // 2) * (thumb_h + header)
        draw.text((x + 12, y + 10), name.upper(), fill=(20, 20, 20))
        sheet.paste(image.resize((thumb_w, thumb_h), Image.Resampling.LANCZOS),
                    (x, y + header))
    comparison = OUTPUT_DIR / "hackaday-cover-shelf-comparison.jpg"
    sheet.save(comparison, "JPEG", quality=96, optimize=True)
    print(f"[hackaday-cover-enhance-test] comparison={comparison}")


if __name__ == "__main__":
    main()
