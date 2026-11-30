#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@module  hackaday-cover-enhance-test.py
@about   Изолированный тест пересборки обложки Hackaday из исходных фотографий.
@purpose Проверяет цвет, детализацию и мягкое соединение фотографий с единым фоном bkg2.
@author  TechLab
@version 1.8.0

Запуск из корня репозитория:
    python _actions/hackaday-cover/hackaday-cover-enhance-test.py

Исходники и рабочая обложка не изменяются. Результаты записываются только в
_actions/hackaday-cover/enhance-test/.
"""

from pathlib import Path
import shutil

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps, ImageStat

ROOT = Path(__file__).resolve().parents[2]
IMG_DIR = ROOT / "_actions" / "hackaday-cover" / "img-cover"
OUTPUT_DIR = ROOT / "_actions" / "hackaday-cover" / "enhance-test"

WIDTH, HEIGHT = 1950, 700
SCALE_X = WIDTH / 1400
SCALE_Y = HEIGHT / 500
PHOTO_HEIGHT = round(320 * SCALE_Y)
PHOTO_TOP = (HEIGHT - PHOTO_HEIGHT) // 2
PHOTO_BOTTOM = PHOTO_TOP + PHOTO_HEIGHT
TOP = [round(x * SCALE_X) for x in [0, 340, 620, 900, 1180, 1400]]
BOTTOM = [round(x * SCALE_X) for x in [0, 260, 540, 820, 1100, 1400]]
DIVIDER = (248, 248, 246)
DIVIDER_WIDTH = round(6 * SCALE_X)

BACKGROUND_BLUR = round(26 * SCALE_Y)
BACKGROUND_BRIGHTNESS = 0.72
PANELS = [
    ("sputnik-1-01.webp", (0.60, 0.52)),
    ("elektronnyj-organ-02.webp", (0.53, 0.52)),
    ("pano-uslovnye-oboznachaniya-01.webp", (0.50, 0.50)),
    ("metronom-signalnyj-21.webp", (0.50, 0.50)),
    ("detektor-pereliva-09.webp", (0.50, 0.50)),
]

# Параметры относятся только к тестовым изображениям. Рабочий скрипт не меняется.
LEVELS = {
    "natural": {
        "photo_color": 1.035, "photo_contrast": 1.045, "photo_sharp": 1.05,
        "bg_brightness": 0.84, "bg_color": 0.92, "bg_contrast": 1.02,
        "bg_blur": 4.0, "fade": 30,
    },
    "balanced": {
        "photo_color": 1.07, "photo_contrast": 1.06, "photo_sharp": 1.10,
        "bg_brightness": 0.91, "bg_color": 1.02, "bg_contrast": 1.04,
        "bg_blur": 3.2, "fade": 38,
    },
    "vivid": {
        "photo_color": 1.11, "photo_contrast": 1.075, "photo_sharp": 1.13,
        "bg_brightness": 0.96, "bg_color": 1.12, "bg_contrast": 1.055,
        "bg_blur": 2.8, "fade": 46,
    },
    "lively": {
        "photo_color": 1.16, "vibrance": 0.24, "photo_contrast": 1.095, "photo_sharp": 1.12,
        "bg_brightness": 0.99, "bg_color": 1.16, "bg_contrast": 1.075,
        "bg_blur": 2.8, "fade": 42,
    },
    "punchy": {
        "photo_color": 1.27, "vibrance": 0.38, "photo_contrast": 1.13, "photo_sharp": 1.16,
        "bg_brightness": 0.94, "bg_color": 1.08, "bg_contrast": 1.09,
        "bg_blur": 3.0, "fade": 38, "preserve_tone": True,
    },
}


def load_rgb(path: Path) -> Image.Image:
    if not path.is_file():
        raise FileNotFoundError(f"Не найден файл: {path}")
    with Image.open(path) as opened:
        return ImageOps.exif_transpose(opened).convert("RGB")


def add_vibrance(image: Image.Image, amount: float) -> Image.Image:
    """Поднимает приглушённые цвета сильнее уже насыщенных."""
    hsv = image.convert("HSV")
    hue, saturation, value = hsv.split()
    saturation = saturation.point(
        lambda s: min(255, round(s + (255 - s) * amount * (s / 255)))
    )
    return Image.merge("HSV", (hue, saturation, value)).convert("RGB")


def enhance_photo(image: Image.Image, settings: dict) -> Image.Image:
    """Усиливает цвет и фактуру, сохраняя исходный цветовой баланс."""
    if not settings.get("preserve_tone"):
        softened = image.filter(ImageFilter.MedianFilter(size=3))
        image = Image.blend(image, softened, 0.12)

        means = ImageStat.Stat(image).mean
        target = sum(means) / 3
        gains = []
        for mean in means:
            gain = 1.0 if mean <= 0 else target / mean
            gains.append(max(0.97, min(1.03, 1.0 + (gain - 1.0) * 0.35)))

        red, green, blue = image.split()
        red = red.point(lambda value: min(255, round(value * gains[0])))
        green = green.point(lambda value: min(255, round(value * gains[1])))
        blue = blue.point(lambda value: min(255, round(value * gains[2])))
        image = Image.merge("RGB", (red, green, blue))

        brightness = ImageStat.Stat(image.convert("L")).mean[0]
        exposure = 1.0 if brightness <= 1 else max(0.97, min(1.04, 128 / brightness))
        image = ImageEnhance.Brightness(image).enhance(exposure)

    image = ImageEnhance.Color(image).enhance(settings["photo_color"])
    image = add_vibrance(image, settings.get("vibrance", 0.0))
    image = ImageEnhance.Contrast(image).enhance(settings["photo_contrast"])
    image = ImageEnhance.Sharpness(image).enhance(settings["photo_sharp"])
    return image.filter(ImageFilter.UnsharpMask(radius=1.0, percent=65, threshold=3))


def boundary_at(top_x: int, bottom_x: int, y: float) -> float:
    return top_x + (bottom_x - top_x) * y / HEIGHT


def panel_mask(index: int, fade: int) -> Image.Image:
    """Маска кадра: мягкая только по горизонтальным краям, диагонали чёткие."""
    left_top, right_top = TOP[index], TOP[index + 1]
    left_bottom, right_bottom = BOTTOM[index], BOTTOM[index + 1]
    x0 = min(left_top, left_bottom)
    x1 = max(right_top, right_bottom)
    panel_width = x1 - x0

    mask = Image.new("L", (panel_width, PHOTO_HEIGHT), 0)
    draw = ImageDraw.Draw(mask)
    draw.polygon(
        [
            (boundary_at(left_top, left_bottom, PHOTO_TOP) - x0, 0),
            (boundary_at(right_top, right_bottom, PHOTO_TOP) - x0, 0),
            (boundary_at(right_top, right_bottom, PHOTO_BOTTOM) - x0, PHOTO_HEIGHT - 1),
            (boundary_at(left_top, left_bottom, PHOTO_BOTTOM) - x0, PHOTO_HEIGHT - 1),
        ],
        fill=255,
    )

    # Плавный альфа-переход внутрь фото. Диагональные границы не размываются.
    pixels = mask.load()
    fade = max(1, min(fade, PHOTO_HEIGHT // 4))
    for y in range(PHOTO_HEIGHT):
        if y < fade:
            alpha = round(255 * (y + 1) / fade)
        elif y >= PHOTO_HEIGHT - fade:
            alpha = round(255 * (PHOTO_HEIGHT - y) / fade)
        else:
            alpha = 255
        if alpha < 255:
            for x in range(panel_width):
                pixels[x, y] = pixels[x, y] * alpha // 255
    return mask


def build(level: str) -> Image.Image:
    settings = LEVELS[level]
    canvas = Image.new("RGB", (WIDTH, HEIGHT), (30, 34, 36))
    separators = []

    for index, (filename, centering) in enumerate(PANELS):
        source = enhance_photo(load_rgb(IMG_DIR / filename), settings)

        left_top, right_top = TOP[index], TOP[index + 1]
        left_bottom, right_bottom = BOTTOM[index], BOTTOM[index + 1]
        x0 = min(left_top, left_bottom)
        x1 = max(right_top, right_bottom)
        panel_width = x1 - x0

        # Фон каждого кадра — продолжение именно его исходной фотографии,
        # как в рабочей сборке. Не подменяем его общим изображением мастерской.
        background = ImageOps.fit(
            source,
            (panel_width, HEIGHT),
            method=Image.Resampling.LANCZOS,
            centering=centering,
        ).filter(ImageFilter.GaussianBlur(BACKGROUND_BLUR))
        background = ImageEnhance.Brightness(background).enhance(BACKGROUND_BRIGHTNESS)

        full_mask = Image.new("L", (panel_width, HEIGHT), 0)
        full_draw = ImageDraw.Draw(full_mask)
        full_draw.polygon(
            [
                (left_top - x0, 0),
                (right_top - x0, 0),
                (right_bottom - x0, HEIGHT - 1),
                (left_bottom - x0, HEIGHT - 1),
            ],
            fill=255,
        )
        canvas.paste(background, (x0, 0), full_mask)

        # Центральная полоса повторяет рабочую геометрию 320 px до масштабирования.
        photo = ImageOps.fit(
            source,
            (panel_width, PHOTO_HEIGHT),
            method=Image.Resampling.LANCZOS,
            centering=centering,
        )
        band_mask = Image.new("L", (panel_width, PHOTO_HEIGHT), 0)
        band_draw = ImageDraw.Draw(band_mask)
        band_draw.polygon(
            [
                (boundary_at(left_top, left_bottom, PHOTO_TOP) - x0, 0),
                (boundary_at(right_top, right_bottom, PHOTO_TOP) - x0, 0),
                (boundary_at(right_top, right_bottom, PHOTO_BOTTOM) - x0, PHOTO_HEIGHT - 1),
                (boundary_at(left_top, left_bottom, PHOTO_BOTTOM) - x0, PHOTO_HEIGHT - 1),
            ],
            fill=255,
        )
        canvas.paste(photo, (x0, PHOTO_TOP), band_mask)

        if index < len(PANELS) - 1:
            separators.append(((right_top, 0), (right_bottom, HEIGHT - 1)))

    draw = ImageDraw.Draw(canvas)
    for start, finish in separators:
        draw.line((start, finish), fill=DIVIDER, width=DIVIDER_WIDTH)

    return canvas


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    reference = IMG_DIR / "hackaday-cover-1900x800.png"
    if reference.is_file():
        shutil.copy2(reference, OUTPUT_DIR / "hackaday-cover-1900x800-reference.png")
        print(f"[hackaday-cover-enhance-test] reference={reference}")
    else:
        raise FileNotFoundError(f"Не найден эталонный коллаж: {reference}")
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
    for index, (name, image) in enumerate(results):
        sheet.paste(
            image.resize((thumb_w, thumb_h), Image.Resampling.LANCZOS),
            (index * thumb_w, header),
        )
        draw.text((index * thumb_w + 16, 14), name.upper(), fill=(20, 20, 20))

    comparison = OUTPUT_DIR / "hackaday-cover-enhance-comparison.jpg"
    sheet.save(comparison, "JPEG", quality=94, optimize=True)
    print(f"[hackaday-cover-enhance-test] comparison={comparison}")


if __name__ == "__main__":
    main()
