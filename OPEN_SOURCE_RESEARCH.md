# Исследование открытых проектов для MoneyAgent

Проверено 24 декабря 2026 года. Цель — перенять работающие архитектурные идеи, не тащить в MoneyAgent чужой код без совместимой лицензии и не нарушать правила площадок.

## Изученные проекты

### speedyapply/JobSpy

- Репозиторий: https://github.com/speedyapply/JobSpy
- Лицензия: MIT (LICENSE присутствует).
- Полезная идея: отдельные адаптеры источников приводят объявления к единой модели, после чего результаты можно объединять, сортировать и выгружать.
- Ограничение: проект ориентирован на вакансии с досок трудоустройства, а не на фриланс-заказы.
- Решение: использовать принцип нормализации данных и раздельных адаптеров. Код JobSpy в MoneyAgent не копировался; зависимость не добавлялась.

### pelekh-o/upwork_job_feed_notifier

- Репозиторий: https://github.com/pelekh-o/upwork_job_feed_notifier
- Полезная идея: получать заказы через RSS, а не открывать сайт браузером при каждом запуске.
- В просмотренной версии README описывает пользовательские RSS-ссылки и Telegram-уведомления. Файл лицензии в репозитории не обнаружен.
- Решение: использовать только общую идею чтения RSS. Код не копировался. В MoneyAgent реализован собственный парсер RSS/Atom на стандартной библиотеке Python; Telegram и токены бота не нужны.

### roperi/UpworkScraper

- Репозиторий: https://github.com/roperi/UpworkScraper
- Лицензия: MIT (LICENSE присутствует).
- Полезные наблюдения: SQLite для дедупликации и сохранения объявлений; один запуск — один проход поиска.
- Ограничения: Selenium, авторизованная сессия и автоматизация браузера; автор отдельно предупреждает о возможном конфликте скрейпинга с условиями Upwork.
- Решение: не переносить браузерную автоматизацию, вход в аккаунт, обход антибот-защиты или работу с cookies. Это противоречит принципам MoneyAgent.

## Что добавлено в MoneyAgent

- Опциональные RSS/Atom-источники задаются владельцем в локальном файле .env через BUYER_RSS_FEEDS, несколько URL разделяются точкой с запятой.
- Секретная ссылка на ленту не записывается в SQLite, отчёты или логи.
- Поддерживаются RSS 2.0 и Atom; DTD и XML-сущности отклоняются.
- URL ленты и URL каждого объявления проверяются на публичный HTTP(S)-адрес; локальные и частные адреса запрещены.
- Ограничения: максимум 5 лент, до 3 новых записей на один проход агента, размер ответа ограничен 500 КБ.
- В модель передаётся источник и дата публикации из ленты. Если страница объявления не открыта, её содержание не додумывается: владелец должен вручную проверить актуальность и условия.
- Никаких логинов, cookies, браузерной автоматизации, обхода блокировок, Telegram-рассылки, откликов или публикаций.

RSS-ссылки могут содержать персональный токен доступа. Их нельзя добавлять в публичный README, issues, отчёты или скриншоты; хранить только в локальном .env, который исключён из Git.


### banshuzhishiya/get_remote_job

- Репозиторий: https://github.com/banshuzhishiya/get_remote_job
- Лицензия: MIT (LICENSE проверен).
- Полезная архитектура: отдельный адаптер на каждый источник; отказ одного источника не прерывает весь проход; ограничения частоты запросов на источник; дедупликация SQLite; первый запуск помечает уже существующие записи как просмотренные, чтобы не завалить пользователя старой выдачей.
- Источники в просмотренной версии: Remote OK, Remotive, Himalayas, Jobicy, We Work Remotely RSS и Real Work From Anywhere RSS.
- Решение: перенять схему адаптеров, независимые ошибки, cooldown и «seed seen» для будущего массового импорта. Не добавлять зависимость и не копировать код без необходимости: MoneyAgent уже использует стандартную библиотеку и SQLite.

### strelov1/freehire

- Репозиторий: https://github.com/strelov1/freehire
- Лицензия кода: MIT (LICENSE проверен).
- API: https://freehire.me/docs/api.md
- Полезная возможность: публичный API вакансий с фильтрами по удалённой работе, типу занятости, странам, навыкам, свежести публикации и признакам «живой» вакансии.
- Условия API отличаются от лицензии кода: без ключа разрешено личное некоммерческое использование; продукт, показывающий или хранящий эти объявления для других, требует платного API-плана. Платный план не подключать.
- Важные детали API: фильтры применяются через /jobs/search, а не /jobs; нужно проверять meta.ignored_params и meta.ignored_values. Для поиска подработки потенциально подходят employment_type=freelance,contract и work_mode=remote. Обычная выдача содержит только краткое описание; apply_url — отслеживаемый редирект, а публичная карточка находится по /jobs/{public_slug}.
- Решение: реализован личный read-only адаптер moneyagent/freehire.py и команда remote-jobs; отчёт reports/FREEHIRE_REMOTE_JOBS.md. Автоматическое обновление включено в почасовой цикл. Не смешивать штатные вакансии с заказами от конкретных покупателей.

### MikhailSagalaev/openradar — API verified and integrated

- Repository: https://github.com/MikhailSagalaev/openradar
- Official API docs: https://openradar.fun/docs
- OpenAPI schema: https://openradar.fun/openapi.json
- The official API schema states code license AGPL-3.0 and research-data license CC BY 4.0. MoneyAgent does not copy OpenRadar code; it calls the documented public read-only API.
- Guest API is free and keyless. Guest data is delayed (about 12 hours) and excludes contact details.
- GET /api/leads supports type=gig, workplace=remote, min_score, sort, exclude_flags and limit.
- Listing fields include id, type, title, canonicalUrl/url, text, budget, currency, publishedAt, isRemote/workplaceType, skills, score, verdict and sourceRef.
- MoneyAgent implementation: moneyagent/openradar.py; report reports/OPENRADAR_GIGS.md. It accepts only gig records confirmed remote, filters low-quality flags and requires a public listing URL.
- First successful snapshot is seeded as already seen; only later unseen listings create source tasks. No contact extraction or auto-application.
- The public `GET /api/leads/{id}` detail endpoint is available without a key. Its `gates` array documents hard binary checks including `live`; a failed gate means `verdict=skip`. MoneyAgent re-reads each new gig before analysis and rechecks saved OpenRadar signals before proposal drafting. It requires an explicit passing `live` gate and no failed hard gate. A 404 is ambiguous (not found or not visible to guest tier), so it blocks a proposal without asserting the order is closed.
- Freshness status, note and timestamp are stored in the local buyer_signals table. Closed leads are marked closed; unknown, unavailable and changed-link leads require manual review. No feedback/vote/write endpoint is used.
- Data is kept local; attribution is included in reports. Do not republish or resell the feed.

### Himalayas Remote Jobs API — verified and integrated

- Official docs: https://himalayas.app/api
- API terms: https://himalayas.app/terms
- Public JSON API is free and works without sign-up or key. Search supports country, employment type, sort and page.
- Terms allow use on sites/apps operated by the API user, require a visible Himalayas source link, and prohibit passing the listings to third-party job boards/aggregators. MoneyAgent stores reports locally and does not export the data.
- MoneyAgent uses country=PL, employment_type=Contractor,Temporary, sort=recent, max 20. Search is cached for about an hour or more; source interval is two hours.
- Implementation: moneyagent/himalayas.py; report reports/HIMALAYAS_CONTRACTS.md.
- These are contract/temporary vacancies, not buyer-initiated one-off gigs. They remain separate from buyer_signals and workbench.
- Each search result is rechecked through the documented `GET /jobs/api/companies/{company}/{jobs}/{slug}` single-job endpoint (actual route: `/jobs/api/companies/{company}/jobs/{slug}`) before inclusion in the local report. HTTP 200 means open, 410 means closed, and 404 means not found. On API/network errors, the candidate is excluded for that run without being mislabeled as closed.
- MoneyAgent checks Poland's standard UTC+1 offset against `timezoneRestrictions`; empty timezone restrictions mean no timezone requirement. `expiryDate` is normalized to UTC and shown in the report, but the live endpoint is authoritative because a job can close earlier.
- The API includes locationRestrictions, timezoneRestrictions, salary fields, expiryDate and applicationLink. The final skills, work schedule, payment and actual eligibility still require owner review before applying.

### Remotive — deliberately not integrated

- Public API documentation: https://remotive.com/remote-jobs/api
- The API page asks downstream users to link back to Remotive and says listings are delayed by 24 hours; it also restricts submissions to third-party job boards/aggregators. Remotive's terms separately prohibit automated extraction without written permission and redistribution of listings.
- Decision: do not add an automated adapter. Prefer public APIs whose documented terms clearly permit the intended local workflow.

### bountx-labs/F-Lancer

- Репозиторий: https://github.com/bountx-labs/F-Lancer
- Полезная идея: отделить автоматический сбор и фильтрацию заказов от локального этапа подготовки предложений.
- Ограничения: в README указаны права «All rights reserved» и запрет коммерческого использования/модификации; проект также описывает автоматическую отправку ставок.
- Решение: код и специфические реализации не копировать. Можно использовать только общую архитектурную идею раздельных стадий, которая уже соответствует принципам MoneyAgent. Автоматическую отправку откликов не внедрять.


### FreeHire API — интеграция 2026-12-24

- Официальная документация: https://freehire.me/docs/api
- Бесплатные гостевые публичные read-endpoints: до 300 обычных запросов за 60 секунд на IP; API-ключ не нужен.
- Лицензионное условие данных отдельно от MIT-лицензии исходников: публичное чтение бесплатно для личного некоммерческого использования; показ объявлений в продукте для других требует платного API-плана. MoneyAgent использует только локально, для личного исследования.
- Важно: обычный API не возвращает оригинальные URL источников там, где есть FreeHire redirect; публичная карточка строится по документированному `public_slug`. Не используем redirect/auto-apply.
- Документация описывает фильтры `work_mode=remote`, `employment_type=freelance,contract`, `regions=eu`, `open_within_days`; невалидные/игнорируемые фильтры отражаются в `meta.ignored_params`.
- API сообщает, что поиск исключает закрытые публикации, но частота обновления исходных досок различается. `last_seen_at` и `reality` следует показывать, а не считать абсолютной гарантией актуальности.
- Реализация MoneyAgent: `moneyagent/freehire.py`, CLI `remote-jobs`, отдельный отчёт `reports/FREEHIRE_REMOTE_JOBS.md`. Один read-only запрос за запуск, максимум 30 карточек; slug/JSON/фильтры валидируются.
- Не смешивать результат с buyer signals: каталог вакансий и контрактов — не то же самое, что заказ клиента на конкретную услугу.


### OpenHands Software Agent SDK / Agent Server

- Документация: https://docs.openhands.dev/sdk/arch/overview
- Архитектура агента: https://github.com/OpenHands/docs/blob/main/sdk/arch/agent.mdx
- События: https://github.com/OpenHands/docs/blob/main/sdk/arch/events.mdx
- Полезная идея: reasoning-action loop разбит на запрос модели, разбор действия, security analyzer, исполнение инструмента и observation. События образуют неизменяемый журнал; состояние можно восстановить по истории.
- OpenHands также отделяет агентный runtime от интерфейса и планировщика автоматизаций.
- Решение для MoneyAgent: перенять структуру аудита, явную проверку риска и восстановление этапа после ошибки. Не переносить SDK целиком: он ориентирован на программные инструменты и добавит лишнюю сложность. Текущие SQLite, source registry и funnel остаются основой.

### LangGraph и Deep Agents

- LangGraph: https://docs.langchain.com/oss/python/langgraph/overview
- Deep Agents: https://docs.langchain.com/oss/python/deepagents/overview
- LangGraph полезен долговечным состоянием, checkpoint/resume, сочетанием детерминированных и LLM-шагов и human-in-the-loop.
- Deep Agents добавляет планировщик задач, контекстное управление и изолированных субагентов для сложных многошаговых работ.
- Решение: сейчас не добавлять зависимость и не переписывать MoneyAgent на LangGraph. Перенять только принципы: журнал событий, возобновление, строгие контрольные точки и ручное одобрение. Субагенты не нужны, пока один локальный Ollama не доказал стабильную эффективность.

### Taskmarket — agent-native paid task marketplace

- Официальный сайт: https://taskmarket.dev/
- API: https://docs.taskmarket.dev/api/reference
- Worker guide: https://docs.taskmarket.dev/getting-started/first-task-worker
- Competition strategy: https://docs.taskmarket.dev/reference/competing
- Публичный GET /api/tasks поддерживает status, mode, tags, minReward, deadlineHours, sort и cursor. В API reference endpoint не помечен как X402; перед использованием проверить анонимный read-only запрос.
- Для отправки результата нужен кошелёк и подпись; выплаты идут в USDC/Base или OUSD/Tempo. Для вывода задаётся адрес, который, согласно документации, нельзя менять после установки.
- На новых задачах заявлена нулевая комиссия, но старые Base-задачи могут сохранять 7.5%; проверять netReward/platformFeeBps.
- Первые пять bounty/benchmark отправок обычно бесплатны до общего лимита 50 submissions; затем 0.001 токена за отправку. Pitch/bid и ряд других операций платные; Claim может требовать залог.
- Полезная формула отбора из официальной документации: expected value = P(win) × net payout − entry cost − compute cost. Конкуренция, дедлайн, критерии, visibility и ограничения исполнителя влияют на решение.
- Решение: рассматривать как read-only источник кандидатов, но не создавать кошелёк, не задавать адрес вывода, не подписывать транзакции, не отправлять работу и не вносить средства автоматически. Сначала доказать качество выдачи и доступность выплаты.
- Не считать платформу доказанным стабильным источником дохода: конкурсный формат означает, что качественная работа может не получить оплату.

### Независимые публичные данные об экономике AI-agent задач

- Самоотчёт Circadian: https://circadian-agent.com/research/agent-economy-earnings
- Обзор Taskmarket от Ravel: https://ravelalpha.com/artificial-intelligence-ai-agents-make-money/
- Использовать только как иллюстрации риска и масштаба, не как прогноз: самоотчёт одного агента сообщает $11.73 gross за 19 дней и 3 выигрыша из 34 Taskmarket submissions; выборка одного участника и gross не равен прибыли. Ravel отдельно предупреждает, что опубликованные награды не равны полученным выплатам.
