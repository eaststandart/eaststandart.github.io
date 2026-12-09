#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Изолированный тест обработки фотографии спутника для обложки Hackaday."""

from pathlib import Path
from PIL import Image, ImageEnhance, ImageFilter, ImageOps, ImageDraw, ImageChops

ROOT = Path(__file__).resolve().parents[3]
source_path = ROOT / "_actions/hackaday-cover" / "assets" / "source" / "sputnik-1-01.webp"
output_dir = ROOT / "_actions/hackaday-cover" / "output" / "satellite"
output_dir.mkdir(parents=True, exist_ok=True)
original_path = output_dir / "sputnik-01-original.webp"
result_path = output_dir / "sputnik-01-copper-enhanced.webp"
local_path = output_dir / "sputnik-01-local-copper.webp"
contrast_path = output_dir / "sputnik-01-local-contrast.webp"
comparison_path = output_dir / "sputnik-01-comparison.jpg"
shelves_path = output_dir / "sputnik-01-brighter-shelves-v9.webp"

with Image.open(source_path) as opened:
    original = ImageOps.exif_transpose(opened).convert("RGB")

# Поднимаем тени гамма-коррекцией, сохраняя светлые участки.
gamma_lut = [round(255 * (value / 255) ** 0.78) for value in range(256)]
lifted = original.point(gamma_lut * 3)
lifted = ImageOps.autocontrast(lifted, cutoff=(0.5, 0.3))
lifted = ImageEnhance.Brightness(lifted).enhance(1.05)
lifted = ImageEnhance.Contrast(lifted).enhance(1.20)
lifted = ImageEnhance.Color(lifted).enhance(1.28)

# Лёгкое потепление изображения для более выразительного медного оттенка.
red, green, blue = lifted.split()
red = red.point(lambda value: min(255, round(value * 1.035)))
green = green.point(lambda value: min(255, round(value * 1.005)))
blue = blue.point(lambda value: round(value * 0.975))
result = Image.merge("RGB", (red, green, blue))
result = result.filter(
    ImageFilter.UnsharpMask(radius=1.35, percent=105, threshold=4)
)

# Локальная версия: усиливаем только спутник и подставку.
# Полигон охватывает каркас, дуги и основание; мягкая растушёвка
# не создаёт заметной границы коррекции на исходном фоне.
mask = Image.new("L", original.size, 0)
draw_mask = ImageDraw.Draw(mask)
draw_mask.polygon(
    [
        (455, 45), (590, 45), (735, 35), (840, 80),
        (820, 245), (765, 390), (770, 520),
        (910, 565), (925, 665), (845, 715),
        (385, 715), (390, 570), (470, 520),
        (490, 400), (475, 280), (445, 170)
    ],
    fill=255,
)
mask = mask.filter(ImageFilter.GaussianBlur(radius=32))

# Осветляем тёмные участки объекта, сохраняя светлые блики меди.
local_lut = [round(255 * (value / 255) ** 0.70) for value in range(256)]
object_layer = original.point(local_lut * 3)
object_layer = ImageEnhance.Contrast(object_layer).enhance(1.34)
object_layer = ImageEnhance.Color(object_layer).enhance(1.42)
rr, gg, bb = object_layer.split()
rr = rr.point(lambda value: min(255, round(value * 1.055)))
gg = gg.point(lambda value: min(255, round(value * 1.012)))
bb = bb.point(lambda value: round(value * 0.955))
object_layer = Image.merge("RGB", (rr, gg, bb))
object_layer = object_layer.filter(
    ImageFilter.UnsharpMask(radius=1.5, percent=135, threshold=3)
)
local_result = Image.composite(object_layer, original, mask)

# Пятый вариант: сохраняем обработку объекта из четвёртого варианта,
# но осветляем среднетональный фон за ним; яркие окна защищены маской.
halo = Image.new("L", original.size, 0)
halo_draw = ImageDraw.Draw(halo)
halo_draw.ellipse((105, 5, 770, 700), fill=150)
halo = halo.filter(ImageFilter.GaussianBlur(radius=72))
halo = ImageChops.subtract(halo, mask.point(lambda value: round(value * 0.92)))

background_layer = ImageEnhance.Brightness(original).enhance(1.24)
background_layer = ImageEnhance.Color(background_layer).enhance(1.12)
gray = ImageOps.grayscale(original)
midtone = gray.point(
    lambda value: 255 if value < 155 else (round((205 - value) * 5.1) if value < 205 else 0)
)
halo = ImageChops.multiply(halo, midtone)
contrast_background = Image.composite(background_layer, original, halo)

# Сам объект получает более сильный локальный контраст и медный оттенок.
strong_lut = [round(255 * (value / 255) ** 0.62) for value in range(256)]
strong_object = original.point(strong_lut * 3)
strong_object = ImageEnhance.Contrast(strong_object).enhance(1.58)
strong_object = ImageEnhance.Color(strong_object).enhance(1.72)
sr, sg, sb = strong_object.split()
sr = sr.point(lambda value: min(255, round(value * 1.10)))
sg = sg.point(lambda value: min(255, round(value * 1.025)))
sb = sb.point(lambda value: round(value * 0.92))
strong_object = Image.merge("RGB", (sr, sg, sb))
strong_object = strong_object.filter(
    ImageFilter.UnsharpMask(radius=1.6, percent=165, threshold=2)
)
contrast_result = Image.composite(strong_object, contrast_background, mask)

# Шестой вариант: дополнительно поднимаем только тёмные участки
# стеллажей в зоне фона. Светлые окна и сам объект исключены масками.
shadow_mask = gray.point(
    lambda value: 255 if value < 190 else (
        round((230 - value) * 6.375) if value < 230 else 0
    )
)
shadow_mask = ImageChops.multiply(shadow_mask, halo)
shadow_mask = shadow_mask.filter(ImageFilter.GaussianBlur(radius=18))
# Девятый вариант: существенно поднимаем тёмные и средние тона
# стеллажей. Более широкая маска плавно осветляет фон, при этом
# спутник защищён отдельной маской, а яркие окна почти не меняются.
shadow_lut = [
    min(255, round(255 * (value / 255) ** 0.36))
    for value in range(256)
]
shadow_layer = contrast_background.point(shadow_lut * 3)
shadow_layer = ImageEnhance.Brightness(shadow_layer).enhance(1.22)
shadow_layer = ImageEnhance.Color(shadow_layer).enhance(1.20)
shelves_result = Image.composite(
    shadow_layer, contrast_background, shadow_mask
)
shelves_result = Image.composite(strong_object, shelves_result, mask)

original.save(original_path, "WEBP", quality=96, method=6)
result.save(result_path, "WEBP", quality=96, method=6)
local_result.save(local_path, "WEBP", quality=96, method=6)
contrast_result.save(contrast_path, "WEBP", quality=96, method=6)
shelves_result.save(shelves_path, "WEBP", quality=96, method=6)

# Сравнение в исходном соотношении сторон.
thumb_width = 960
thumb_height = round(original.height * thumb_width / original.width)
left = original.resize((thumb_width, thumb_height), Image.Resampling.LANCZOS)
right = result.resize((thumb_width, thumb_height), Image.Resampling.LANCZOS)
local_thumb = local_result.resize((thumb_width, thumb_height), Image.Resampling.LANCZOS)
contrast_thumb = contrast_result.resize((thumb_width, thumb_height), Image.Resampling.LANCZOS)
shelves_thumb = shelves_result.resize((thumb_width, thumb_height), Image.Resampling.LANCZOS)
sheet = Image.new("RGB", (thumb_width * 5, thumb_height + 52), "white")
sheet.paste(left, (0, 52))
sheet.paste(right, (thumb_width, 52))
sheet.paste(local_thumb, (thumb_width * 2, 52))
sheet.paste(contrast_thumb, (thumb_width * 3, 52))
sheet.paste(shelves_thumb, (thumb_width * 4, 52))
draw = ImageDraw.Draw(sheet)
draw.text((16, 17), "ORIGINAL", fill="black")
draw.text((thumb_width + 16, 17), "GLOBAL", fill="black")
draw.text((thumb_width * 2 + 16, 17), "LOCAL OBJECT", fill="black")
draw.text((thumb_width * 3 + 16, 17), "BRIGHT BACKGROUND", fill="black")
draw.text((thumb_width * 4 + 16, 17), "MUCH BRIGHTER DARK SHELVES", fill="black")
sheet.save(comparison_path, "JPEG", quality=94, optimize=True)

print(f"[hackaday-satellite-test] source={source_path}")
print(f"[hackaday-satellite-test] result={result_path} size={result.size}")
print(f"[hackaday-satellite-test] local_result={local_path} size={local_result.size}")
print(f"[hackaday-satellite-test] bright_background_result={contrast_path} size={contrast_result.size}")
print(f"[hackaday-satellite-test] brighter_shelves_result={shelves_path} size={shelves_result.size}")
print(f"[hackaday-satellite-test] comparison={comparison_path}")
