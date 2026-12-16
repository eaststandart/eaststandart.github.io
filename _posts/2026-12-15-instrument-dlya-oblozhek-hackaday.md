---
layout: page
title: "Инструмент для создания обложек Hackaday"
description: "Открытый Python-инструмент для подготовки обложек проектов Hackaday."
author: ["TechLab"]
sources: ["[Исходный код на GitHub](https://github.com/eaststandart/techlab-hackaday-cover)", "[Проект на Hackaday.io](https://hackaday.io/project/207772-techlab-hackaday-cover)"]
date: 2026-12-15
keywords: [Hackaday, обложка Hackaday, Hackaday Cover, Hackaday Background, Python, обработка изображений]
---

Для подготовки обложек проектов и профиля на Hackaday создан отдельный открытый репозиторий **TechLab Hackaday Cover**.

![[../assets/img/2026-12-15-instrument-dlya-oblozhek-hackaday-1797383495255-2026-12-16.webp]]

Сейчас реализована сборка обложки размером 1950 × 700 из пяти фотографий с диагональной компоновкой. Фон, расположение и кадрирование фотографий задаются в YAML-конфигурации.

Сборку можно запустить вручную через GitHub Actions или выполнить локально по инструкции в репозитории. Это пример реализованной компоновки, а не универсальный редактор.

![Пример обложки профиля Hackaday](https://raw.githubusercontent.com/eaststandart/techlab-hackaday-cover/main/output/hackaday-cover-1950x700_main.png)
![Пример обложки проекта Hackaday](https://raw.githubusercontent.com/eaststandart/techlab-hackaday-cover/main/output/hackaday-cover-1950x700.png)
