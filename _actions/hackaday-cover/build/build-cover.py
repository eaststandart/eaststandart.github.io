from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps, ImageStat

ROOT = Path.cwd()
OUTPUT = ROOT / "_actions/hackaday-cover/output/hackaday-cover-1950x700.png"
SIZE = (1950, 700)
SCALE_X = SIZE[0] / 1400
SCALE_Y = SIZE[1] / 500
PHOTO_HEIGHT = round(320 * SCALE_Y)
PHOTO_TOP = (SIZE[1] - PHOTO_HEIGHT) // 2
PHOTO_BOTTOM = PHOTO_TOP + PHOTO_HEIGHT
DIVIDER = (248, 248, 246)
DIVIDER_WIDTH = round(6 * SCALE_X)
BACKGROUND_BLUR = round(26 * SCALE_Y)
BACKGROUND_BRIGHTNESS = 0.72

def enhance_photo(image):
    """Мягкая коррекция шума, баланса белого, контраста и резкости."""
    # Слабое подавление цветового шума с сохранением исходной фактуры.
    softened = image.filter(ImageFilter.MedianFilter(size=3))
    image = Image.blend(image, softened, 0.12)

    # Осторожная коррекция баланса белого: ограничиваем сдвиг каналов.
    means = ImageStat.Stat(image).mean
    target = sum(means) / 3
    for channel, mean in enumerate(means):
        gain = 1.0 if mean <= 0 else target / mean
        gain = max(0.97, min(1.03, 1.0 + (gain - 1.0) * 0.35))
        if channel == 0:
            red_gain = gain
        elif channel == 1:
            green_gain = gain
        else:
            blue_gain = gain
    red, green, blue = image.split()
    red = red.point(lambda value: min(255, round(value * red_gain)))
    green = green.point(lambda value: min(255, round(value * green_gain)))
    blue = blue.point(lambda value: min(255, round(value * blue_gain)))
    image = Image.merge("RGB", (red, green, blue))

    # Небольшое выравнивание яркости без агрессивного осветления.
    brightness = ImageStat.Stat(image.convert("L")).mean[0]
    exposure = 1.0 if brightness <= 1 else max(0.97, min(1.04, 128 / brightness))
    image = ImageEnhance.Brightness(image).enhance(exposure)

    # Локально воспринимаемая фактура и цвет — без перерисовки объектов.
    image = ImageEnhance.Color(image).enhance(1.04)
    image = ImageEnhance.Contrast(image).enhance(1.06)
    image = image.filter(
        ImageFilter.UnsharpMask(radius=1.0, percent=55, threshold=3)
    )
    return image

PANELS = [
    # Смещение кадра 1 влево примерно на 10% за счёт сдвига окна кадрирования вправо.
    ("_actions/hackaday-cover/assets/reference/sputnik-1_02.jpg", (0.60, 0.52)),
    ("_actions/hackaday-cover/assets/source/elektronnyj-organ-02.webp", (0.53, 0.52)),
    ("_actions/hackaday-cover/assets/source/pano-uslovnye-oboznachaniya-01.webp", (0.50, 0.50)),
    ("_actions/hackaday-cover/assets/source/metronom-signalnyj-21.webp", (0.50, 0.50)),
    ("_actions/hackaday-cover/assets/source/detektor-pereliva-09.webp", (0.50, 0.50)),
]

# Наклонные границы повторяют расположение кадров в предыдущем коллаже.
TOP = [round(x * SCALE_X) for x in [0, 340, 620, 900, 1180, 1400]]
BOTTOM = [round(x * SCALE_X) for x in [0, 260, 540, 820, 1100, 1400]]

def boundary_at(top_x, bottom_x, y):
    return top_x + (bottom_x - top_x) * y / SIZE[1]

canvas = Image.new("RGB", SIZE, (30, 34, 36))
separators = []

for index, (relative_path, centering) in enumerate(PANELS):
    source_path = ROOT / relative_path
    if not source_path.is_file():
        raise FileNotFoundError(f"Не найден исходник: {relative_path}")

    with Image.open(source_path) as opened:
        source = ImageOps.exif_transpose(opened).convert("RGB")

    if source.size != (1280, 720):
        source = ImageOps.fit(
            source,
            (1280, 720),
            method=Image.Resampling.LANCZOS,
            centering=centering,
        )

    source = enhance_photo(source)

    left_top, right_top = TOP[index], TOP[index + 1]
    left_bottom, right_bottom = BOTTOM[index], BOTTOM[index + 1]
    x0 = min(left_top, left_bottom)
    x1 = max(right_top, right_bottom)
    panel_width = x1 - x0

    # Размытое продолжение каждой исходной фотографии заполняет верх и низ холста.
    background = ImageOps.fit(
        source,
        (panel_width, SIZE[1]),
        method=Image.Resampling.LANCZOS,
        centering=centering,
    ).filter(ImageFilter.GaussianBlur(BACKGROUND_BLUR))
    background = ImageEnhance.Brightness(background).enhance(BACKGROUND_BRIGHTNESS)

    full_mask = Image.new("L", (panel_width, SIZE[1]), 0)
    full_draw = ImageDraw.Draw(full_mask)
    full_draw.polygon(
        [
            (left_top - x0, 0),
            (right_top - x0, 0),
            (right_bottom - x0, SIZE[1] - 1),
            (left_bottom - x0, SIZE[1] - 1),
        ],
        fill=255,
    )
    canvas.paste(background, (x0, 0), full_mask)

    # Чёткая исходная фотография занимает центральную полосу высотой ровно 320 px.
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
        separators.append(((right_top, 0), (right_bottom, SIZE[1] - 1)))

draw = ImageDraw.Draw(canvas)
for start, finish in separators:
    draw.line((start, finish), fill=DIVIDER, width=DIVIDER_WIDTH)

OUTPUT.parent.mkdir(parents=True, exist_ok=True)
canvas.save(OUTPUT, "PNG", optimize=True)

with Image.open(OUTPUT) as result:
    if result.size != SIZE:
        raise RuntimeError(f"Неверный размер: {result.size}")

print(
    f"[hackaday-cover] Готово: {OUTPUT} ({SIZE[0]}x{SIZE[1]}), "
    f"полоса фото {PHOTO_HEIGHT}px, фон сверху/снизу, кадр 1 смещён влево"
)
