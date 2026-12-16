---
workflow: "добавить раздел 🗃️ типа картотеки (или значок), куда списком скинуть незадокументированные разделы - типа справочная, журнал, медиа и т.п."
layout: home
title: Творческая лаборатория познавательного развития
description: "Платформа для тех, кто хочет знать как всё устроено и создавать технологии своими руками."
header_theme: classic
---

<div class="grid-container"> 
    <!-- БЛОК 1 -->
    <section class="category-card my-projects">
        <div class="card-header">
            <img src="/assets/icons/ugolok-mladshego-konstruktora.svg" alt="⚙️" class="section-icon">
            <h2>Уголок младшего конструктора</h2>
        </div>
        <ul class="project-list">
            <li><a href="/biblio/">📚 Список литературы</a></li>
            <li><a href="/diary/">📝 Дневник инженера</a></li>
            <li><a href="/projects/">🗂️ Учебные проекты</a></li>
            <li><a href="/faire/">🔥 Ярмарка поделок</a></li>
            <li><a href="/inspiration/">🛫 Техническое вдохновение</a></li>
            <li><a href="/tools/">🛠 Полезные инструменты</a></li>
        </ul>
    </section>

    <!-- БЛОК 2: ЧТО НОВОГО -->
    <section class="category-card site-news">
        <div class="card-header">
            <img src="/assets/icons/chto-novogo.svg" alt="📰" class="section-icon">
            <h2>Что нового?</h2>
            <!-- КНОПКИ СВЯЗИ -->
			<div class="social-badge-wrapper">
    			<a href="https://hackaday.io/eaststandart"  title="Hackaday.io" class="social-badge-click social-hackaday" rel="noopener">
                    <img src="/assets/icons/logo-hackaday.svg" alt="Hackaday.io" class="social-img-brand">
                 </a>
			    <a href="https://github.com/eaststandart/eaststandart.github.io/discussions/" title="GitHub Discussions" class="social-badge-click social-github">
			        <img src="/assets/icons/logo-github.svg" alt="GitHub" class="social-img-brand">
			    </a>
			    <a href="https://t.me/RadiotekhnikaClub" title="Telegram" class="social-badge-click social-telegram" rel="noopener noreferrer">
			        <img src="/assets/icons/logo-telegram.svg" alt="Telegram" class="social-img-brand">
			    </a>
			</div>
        </div>
        <!-- Смысловой контейнер для изоляции стилей обновлений Главной -->
        <div class="home-news-feed">
            <ul id="posts-list" style="list-style: none; padding: 0; margin: 0;">
                {% include feed.liquid type="home" %}
            </ul>
        </div>
        <div id="home-news-pagination"></div>
    </section>

    <!-- БЛОК 3: РЕЗЕРВ -->
    <section class="category-card tech-creative">
        <div class="card-header">
            <img src="/assets/icons/detskij-inzhenernyj-klub.svg" alt="✨" class="section-icon">
            <h2>Информация юным техникам</h2>
        </div>
        <ul class="project-list">
            <li><a href="#">✨ Деятельность клуба</a></li>
            <li><a href="#">🎓 Регулярные занятия</a></li>
            <li><a href="#">🪁 Детско-юношеский лагерь</a></li>
            <li><a href="/process/">🎨 Творческий процесс</a></li>
            <li><a href="/engineers/">💥 Работы юных инженеров</a></li>
        </ul>
    </section>
</div>

{% include pagination.liquid list_id="posts-list" controls_id="home-news-pagination" %}
