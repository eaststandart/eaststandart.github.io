#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  hackaday-cover-enhance-test.py
@about   Изолированный тест цветокоррекции фотографий и фона шапки Hackaday.
@purpose Сравнивает три варианта улучшения цвета с мягким переходом от фотографий к общему фону.
@author  TechLab
@version 1.1.0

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
PHOTO_TOP, PHOTO_BOTTOM = 126, 574
PHOTO_HEIGHT = PHOTO_BOTTOM - PHOTO_TOP
DIVIDER = (248, 248, 246)
DIVIDER_WIDTH = 8

# Точная геометрия из рабочего hackaday-cover.py.
TOP_X = [0, 474, 864, 1254, 1646, 1950]
BOTTOM_X = [0, 362, 753, 1142, 1532, 1950]

PANELS = [
    ("sputnik-1-01.webp", (0.60, 0.52)),
    ("elektronnyj-organ-02.webp", (0.53, 0.52)),
    ("pano-uslovnye-oboznachaniya-01.webp", (0.50, 0.50)),
    ("metronom-signalnyj-21.webp", (0.50, 0.50)),
    ("detektor-pereliva-09.webp", (0.50, 0.50)),
]

# Параметры подобраны так, чтобы различия были видны, но не выглядели
# как чрезмерная HDR-обработка.
LEVELS = {
    "natural": {
        "color": 1.00, "contrast": 1.025, "brightness": 1.00,
        "sharpness": 1.04, "unsharp": 28,
        "bg_brightness": 0.94, "bg_color": 1.08,
        "bg_contrast": 1.035, "bg_blur": 2.0, "feather": 28,
    },
    "balanced": {
        "color": 1.10, "contrast": 1.065, "brightness": 1.025,
        "sharpness": 1.10, "unsharp": 38,
        "bg_brightness": 0.99, "bg_color": 1.16,
        "bg_contrast": 1.06, "bg_blur": 1.8, "feather": 32,
    },
    "vivid": {
        "color": 1.16, "contrast": 1.09, "brightness": 1.035,
        "sharpness": 1.14, "unsharp": 42,
        "bg_brightness": 1.02, "bg_color": 1.22,
        "bg_contrast": 1.08, "bg_blur": 1.5, "feather": 36,
    },
}


def enhance_photo(image: Image.Image, settings: dict) -> Image.Image:
    """Умеренная цвето- и тонокоррекция без изменения содержимого кадра."""
    image = ImageEnhance.Brightness(image).enhance(settings["brightness"])
    image = ImageEnhance.Color(image).enhance(settings["color"])
    image = ImageEnhance.Contrast(image).enhance(settings["contrast"])
    image = ImageEnhance.Sharpness(image).enhance(settings["sharpness"])
    return image.filter(
        ImageFilter.UnsharpMask(
            radius=0.9,
            percent=settings["unsharp"],
            threshold=4,
        )
    )


def make_background(settings: dict) -> Image.Image:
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
    background = ImageEnhance.Brightness(background).enhance(
        settings["bg_brightness"]
    )
    background = ImageEnhance.Color(background).enhance(settings["bg_color"])
    background = ImageEnhance.Contrast(background).enhance(
        settings["bg_contrast"]
    )
    return background.filter(
        ImageFilter.GaussianBlur(settings["bg_blur"])
    )


def make_photo_layer(settings: dict) -> Image.Image:
    """Собирает пять резких панелей по геометрии рабочего скрипта."""
    layer = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))

    for index, (filename, centering) in enumerate(PANELS):
        source_path = IMG_DIR / filename
        if not source_path.is_file():
            raise FileNotFoundError(f"Не найден исходник: {source_path}")

        with Image.open(source_path) as opened:
            source = ImageOps.exif_transpose(opened).convert("RGB")
        source = enhance_photo(source, settings)

        lt, rt = TOP_X[index], TOP_X[index + 1]
        lb, rb = BOTTOM_X[index], BOTTOM_X[index + 1]
        x0 = min(lt, lb)
        x1 = max(rt, rb)
        panel_width = x1 - x0

        photo = ImageOps.fit(
            source,
            (panel_width, PHOTO_HEIGHT),
            method=Image.Resampling.LANCZOS,
            centering=centering,
        )

        def edge(top_x: int, bottom_x: int, y: int) -> float:
            return top_x + (bottom_x - top_x) * y / HEIGHT

        left_top = edge(lt, lb, PHOTO_TOP)
        right_top = edge(rt, rb, PHOTO_TOP)
        left_bottom = edge(lt, lb, PHOTO_BOTTOM)
        right_bottom = edge(rt, rb, PHOTO_BOTTOM)

        mask = Image.new("L", (panel_width, PHOTO_HEIGHT), 0)
        draw = ImageDraw.Draw(mask)
        draw.polygon(
            [
                (round(left_top - x0), 0),
                (round(right_top - x0), 0),
                (round(right_bottom - x0), PHOTO_HEIGHT - 1),
                (round(left_bottom - x0), PHOTO_HEIGHT - 1),
            ],
            fill=255,
        )
        layer.paste(photo, (x0, PHOTO_TOP), mask)

    return layer


def make_vertical_feather(feather: int) -> Image.Image:
    """Создаёт плавную альфа-маску только по верхнему и нижнему краю фото."""
    mask = Image.new("L", (WIDTH, HEIGHT), 0)
    pixels = mask.load()

    for y in range(PHOTO_TOP, PHOTO_BOTTOM):
        if y < PHOTO_TOP + feather:
            t = (y - PHOTO_TOP) / feather
            alpha = round(255 * (t * t * (3 - 2 * t)))
        elif y >= PHOTO_BOTTOM - feather:
            t = (PHOTO_BOTTOM - 1 - y) / feather
            t = max(0.0, min(1.0, t))
            alpha = round(255 * (t * t * (3 - 2 * t)))
        else:
            alpha = 255

        for x in range(WIDTH):
            pixels[x, y] = alpha

    return mask


def compose(level: str) -> Image.Image:
    settings = LEVELS[level]
    background = make_background(settings)
    photo_layer = make_photo_layer(settings)
    alpha = make_vertical_feather(settings["feather"])

    # Единый фон находится под всей фотокомпозицией. Переход выполняется
    # только по верхней и нижней границам фото, а не размывает диагонали.
    result = Image.composite(photo_layer, background, alpha)

    draw = ImageDraw.Draw(result)
    for index in range(1, 5):
        draw.line(
            (TOP_X[index], 0, BOTTOM_X[index], HEIGHT - 1),
            fill=DIVIDER,
            width=DIVIDER_WIDTH,
        )
    return result


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    results = []

    for level in LEVELS:
        result = compose(level)
        output_path = OUTPUT_DIR / f"hackaday-cover-{level}-1950x700.png"
        result.save(output_path, "PNG", optimize=True)
        results.append((level, result))
        print(
            f"[hackaday-cover-enhance-test] level={level} "
            f"saved={output_path} size={result.size}"
        )

    thumb_width = 1170
    thumb_height = round(HEIGHT * thumb_width / WIDTH)
    header = 44
    sheet = Image.new(
        "RGB",
        (thumb_width * len(results), thumb_height + header),
        "white",
    )
    draw = ImageDraw.Draw(sheet)

    for index, (level, result) in enumerate(results):
        thumb = result.resize(
            (thumb_width, thumb_height),
            Image.Resampling.LANCZOS,
        )
        x = index * thumb_width
        sheet.paste(thumb, (x, header))
        draw.text((x + 16, 14), level.upper(), fill=(20, 20, 20))

    comparison = OUTPUT_DIR / "hackaday-cover-enhance-comparison.jpg"
    sheet.save(comparison, "JPEG", quality=94, optimize=True)
    print(f"[hackaday-cover-enhance-test] comparison={comparison}")


if __name__ == "__main__":
    main()
