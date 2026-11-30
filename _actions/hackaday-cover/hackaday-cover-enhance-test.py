#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  hackaday-cover-enhance-test.py
@about   Изолированный тест улучшения готовой обложки Hackaday.
@purpose Сохраняет композицию базовой обложки с bkg2, корректирует фотополосу и фон
         и умеренно корректирует центральную полосу фотографий.
@author  TechLab
@version 1.2.0

Запуск из корня репозитория:
    python _actions/hackaday-cover/hackaday-cover-enhance-test.py

Исходники и рабочая обложка не изменяются. Результаты записываются только в
_actions/hackaday-cover/enhance-test/.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parents[2]
IMG_DIR = ROOT / "_actions" / "hackaday-cover" / "img-cover"
OUTPUT_DIR = ROOT / "_actions" / "hackaday-cover" / "enhance-test"

WIDTH, HEIGHT = 1950, 700
PHOTO_TOP, PHOTO_BOTTOM = 126, 574
TOP_X = [0, 474, 864, 1254, 1646, 1950]
BOTTOM_X = [0, 362, 753, 1142, 1532, 1950]
DIVIDER_COLOR = (247, 247, 244)
DIVIDER_WIDTH = 8
EDGE_FEATHER = 12

SOURCE = IMG_DIR / "hackaday-cover-1950x700-bkg2-test.png"
WORKSHOP_SOURCE = IMG_DIR / "bkg2.jpg"

LEVELS = {
    "natural": {
        "color": 1.025, "contrast": 1.015, "brightness": 1.005,
        "sharpness": 1.04, "unsharp": 18,
        "bg_brightness": 0.88, "bg_color": 1.02,
        "bg_contrast": 1.025, "bg_blur": 2.4,
    },
    "balanced": {
        "color": 1.075, "contrast": 1.035, "brightness": 1.015,
        "sharpness": 1.08, "unsharp": 26,
        "bg_brightness": 0.94, "bg_color": 1.10,
        "bg_contrast": 1.045, "bg_blur": 2.0,
    },
    "vivid": {
        "color": 1.12, "contrast": 1.055, "brightness": 1.02,
        "sharpness": 1.11, "unsharp": 32,
        "bg_brightness": 0.98, "bg_color": 1.16,
        "bg_contrast": 1.06, "bg_blur": 1.8,
    },
}


def load_rgb(path: Path) -> Image.Image:
    if not path.is_file():
        raise FileNotFoundError(f"Не найден файл: {path}")
    with Image.open(path) as opened:
        return ImageOps.exif_transpose(opened).convert("RGB")


def photo_region_mask() -> Image.Image:
    """Точная маска центральной фотополосы из геометрии рабочего скрипта."""
    mask = Image.new("L", (WIDTH, HEIGHT), 0)
    draw = ImageDraw.Draw(mask)
    for i in range(5):
        lt, rt = TOP_X[i], TOP_X[i + 1]
        lb, rb = BOTTOM_X[i], BOTTOM_X[i + 1]
        left_top = lt + (lb - lt) * PHOTO_TOP / HEIGHT
        right_top = rt + (rb - rt) * PHOTO_TOP / HEIGHT
        left_bottom = lt + (lb - lt) * PHOTO_BOTTOM / HEIGHT
        right_bottom = rt + (rb - rt) * PHOTO_BOTTOM / HEIGHT
        draw.polygon(
            [
                (round(left_top), PHOTO_TOP),
                (round(right_top), PHOTO_TOP),
                (round(right_bottom), PHOTO_BOTTOM),
                (round(left_bottom), PHOTO_BOTTOM),
            ],
            fill=255,
        )
    return mask


def background_masks() -> tuple[Image.Image, Image.Image]:
    """Маски фоновых трапеций; небольшое смягчение только у стыка с фото."""
    top = Image.new("L", (WIDTH, HEIGHT), 0)
    bottom = Image.new("L", (WIDTH, HEIGHT), 0)
    td, bd = ImageDraw.Draw(top), ImageDraw.Draw(bottom)

    for i in range(5):
        lt, rt = TOP_X[i], TOP_X[i + 1]
        lb, rb = BOTTOM_X[i], BOTTOM_X[i + 1]
        top_edge_y = PHOTO_TOP + EDGE_FEATHER
        bottom_edge_y = PHOTO_BOTTOM - EDGE_FEATHER
        xlt = lt + (lb - lt) * top_edge_y / HEIGHT
        xrt = rt + (rb - rt) * top_edge_y / HEIGHT
        xlb = lt + (lb - lt) * bottom_edge_y / HEIGHT
        xrb = rt + (rb - rt) * bottom_edge_y / HEIGHT
        td.polygon(
            [(lt, 0), (rt, 0), (xrt, top_edge_y), (xlt, top_edge_y)],
            fill=255,
        )
        bd.polygon(
            [(xlb, bottom_edge_y), (xrb, bottom_edge_y),
             (rb, HEIGHT - 1), (lb, HEIGHT - 1)],
            fill=255,
        )

    # Растушёвываем только горизонтальный стык с фотополосой.
    # Диагональные границы панелей остаются чёткими.
    top_pixels = top.load()
    bottom_pixels = bottom.load()
    for y in range(PHOTO_TOP - EDGE_FEATHER, PHOTO_TOP + EDGE_FEATHER + 1):
        t = (PHOTO_TOP + EDGE_FEATHER - y) / (2 * EDGE_FEATHER)
        alpha = round(255 * max(0.0, min(1.0, t)))
        for x in range(WIDTH):
            top_pixels[x, y] = top_pixels[x, y] * alpha // 255
    for y in range(PHOTO_BOTTOM - EDGE_FEATHER, PHOTO_BOTTOM + EDGE_FEATHER + 1):
        t = (y - (PHOTO_BOTTOM - EDGE_FEATHER)) / (2 * EDGE_FEATHER)
        alpha = round(255 * max(0.0, min(1.0, t)))
        for x in range(WIDTH):
            bottom_pixels[x, y] = bottom_pixels[x, y] * alpha // 255
    return top, bottom


def build(level: str) -> Image.Image:
    s = LEVELS[level]
    original = load_rgb(SOURCE)
    if original.size != (WIDTH, HEIGHT):
        raise ValueError(f"Ожидался размер {WIDTH}x{HEIGHT}, получен {original.size}")

    workshop = load_rgb(WORKSHOP_SOURCE)
    workshop = ImageOps.fit(
        workshop, (WIDTH, HEIGHT),
        method=Image.Resampling.LANCZOS,
        centering=(0.5, 0.5),
    )
    workshop = ImageEnhance.Brightness(workshop).enhance(s["bg_brightness"])
    workshop = ImageEnhance.Color(workshop).enhance(s["bg_color"])
    workshop = ImageEnhance.Contrast(workshop).enhance(s["bg_contrast"])
    workshop = workshop.filter(ImageFilter.GaussianBlur(s["bg_blur"]))

    # Корректируется только фотополоса готового коллажа, без пересборки кадров.
    enhanced = ImageEnhance.Brightness(original).enhance(s["brightness"])
    enhanced = ImageEnhance.Color(enhanced).enhance(s["color"])
    enhanced = ImageEnhance.Contrast(enhanced).enhance(s["contrast"])
    enhanced = ImageEnhance.Sharpness(enhanced).enhance(s["sharpness"])
    enhanced = enhanced.filter(
        ImageFilter.UnsharpMask(radius=0.8, percent=s["unsharp"], threshold=4)
    )
    photo_mask = photo_region_mask()
    result = Image.composite(enhanced, original, photo_mask)

    top_mask, bottom_mask = background_masks()
    # Фон смешивается поверх исходной обложки только в пределах масок.
    top_layer = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
    top_layer.paste(workshop.crop((0, 0, WIDTH, PHOTO_TOP)), (0, 0))
    result = Image.composite(top_layer, result, top_mask)

    bottom_layer = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
    bottom_layer.paste(
        workshop.crop((0, PHOTO_BOTTOM, WIDTH, HEIGHT)), (0, PHOTO_BOTTOM)
    )
    result = Image.composite(bottom_layer, result, bottom_mask)

    draw = ImageDraw.Draw(result)
    for i in range(1, 5):
        draw.line(
            (TOP_X[i], 0, BOTTOM_X[i], HEIGHT - 1),
            fill=DIVIDER_COLOR,
            width=DIVIDER_WIDTH,
        )
    return result


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    results = []
    for level in LEVELS:
        image = build(level)
        target = OUTPUT_DIR / f"hackaday-cover-{level}-1950x700.png"
        image.save(target, "PNG", optimize=True)
        results.append((level, image))
        print(f"[hackaday-cover-enhance-test] level={level} saved={target}")

    thumb_w = 1170
    thumb_h = round(HEIGHT * thumb_w / WIDTH)
    header = 44
    sheet = Image.new("RGB", (thumb_w * len(results), thumb_h + header), "white")
    draw = ImageDraw.Draw(sheet)
    for i, (name, image) in enumerate(results):
        sheet.paste(
            image.resize((thumb_w, thumb_h), Image.Resampling.LANCZOS),
            (i * thumb_w, header),
        )
        draw.text((i * thumb_w + 16, 14), name.upper(), fill=(20, 20, 20))
    comparison = OUTPUT_DIR / "hackaday-cover-enhance-comparison.jpg"
    sheet.save(comparison, "JPEG", quality=94, optimize=True)
    print(f"[hackaday-cover-enhance-test] comparison={comparison}")


if __name__ == "__main__":
    main()
