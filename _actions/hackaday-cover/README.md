# Hackaday Cover

Каталог автоматической сборки обложки Hackaday и изолированных тестов обработки изображений.

## Структура

- `build/build-cover.py` — собирает коллаж 1950×700 из пяти фотографий; первый кадр берётся из `assets/reference/спутник-1_02.jpg` и приводится к 1280×720.
- `build/add-background.py` — заменяет верхнюю и нижнюю фоновые области фоном `assets/background/bkg.jpg`. Центральная полоса фотографий сохраняется.
- `assets/source/` — фотографии для основной сборки и теста спутника.
- `assets/background/` — общий фон мастерской.
- `assets/reference/` — исходные, исторические и сравнительные материалы.
- `build/satellite.py` — экспериментальная обработка фотографии спутника; результаты теста сохраняются в `output/satellite/`.
- `build/enhancement.py` — экспериментальные варианты цветокоррекции; результаты сохраняются в `output/enhancement/`.
- `output/` — результаты основной сборки обложки.

## Workflows

- `.github/workflows/hackaday-cover.yml` — основная сборка и сохранение `hackaday-cover-1950x700.png`.
- `.github/workflows/hackaday-satellite.yml` — тест обработки спутника. Установка выбранного результата выполняется только при наличии маркера `[install-satellite]` в сообщении push.
- `.github/workflows/hackaday-cover-enhance.yml` — тест цветокоррекции без изменения исходников и публикации обложки.

Результаты тестов сохраняются в `output/satellite/` и `output/enhancement/` и передаются как GitHub Actions artifacts.
