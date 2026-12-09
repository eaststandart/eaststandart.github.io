# Hackaday Cover

Каталог автоматической сборки обложки Hackaday и изолированных тестов обработки изображений.

## Структура

- `build/build-cover.py` — собирает коллаж 1950×700 из пяти исходных фотографий.
- `build/add-background.py` — заменяет верхнюю и нижнюю фоновые области общим фоном мастерской. Центральная полоса фотографий сохраняется.
- `assets/source/` — фотографии для основной сборки и теста спутника.
- `assets/background/` — общий фон мастерской.
- `assets/reference/` — исходные, исторические и сравнительные материалы.
- `build/satellite.py` — экспериментальная обработка фотографии спутника; результаты теста сохраняются в `output/satellite/`.
- `build/enhancement.py` — экспериментальные варианты цветокоррекции; результаты сохраняются в `output/enhancement/`.
- `output/` — результаты основной сборки обложки.

## Workflows

- `.github/workflows/hackaday-cover.yml` — основная сборка и сохранение двух итоговых PNG.
- `.github/workflows/hackaday-satellite-test.yml` — тест обработки спутника. Установка выбранного результата выполняется только при наличии маркера `[install-satellite]` в сообщении push.
- `.github/workflows/hackaday-cover-enhance-test.yml` — тест цветокоррекции без изменения исходников и публикации обложки.

Результаты тестов сохраняются в `output/satellite/` и `output/enhancement/` и передаются как GitHub Actions artifacts.
