"""Evidence-led shortlist of potentially fast first-payment routes."""
from __future__ import annotations

CHECKED = "2026-12-24"

ROUTES = [
    {"name":"Adwa — оплачиваемые задания с телефона/ноутбука","type":"microtask","region":"Poland","entry_cost":5,"time_score":5,"barrier_score":4,"payout_score":5,"fit_unknown_penalty":1,
     "summary":"Бесплатное подключение; оплата за каждое принятое задание; заявлен вывод в течение 3 рабочих дней после запроса.",
     "requirements":"18+; смартфон или ноутбук; английский для инструкций; задачи на разных языках зависят от профиля. Доступность заданий меняется.",
     "payout":"Банк/Payoneer/Wise/PayPal/USDC — конкретный метод подтверждается при регистрации; минимальный порог и комиссии публично не указаны.",
     "risk":"Неизвестны объём заданий и ставка до появления доступных заданий; проверить методы и порог до выполнения работы.",
     "url":"https://adwadatasolutions.com/contribute/poland","evidence":"Официальная страница Adwa для Польши."},
    {"name":"uTest — тестирование приложений и сайтов","type":"testing","region":"Poland","entry_cost":4,"time_score":3,"barrier_score":3,"payout_score":2,"fit_unknown_penalty":2,
     "summary":"Официальная доска проектов показывает задания с фильтром Poland; конкретный проект и приглашение зависят от профиля и устройства.",
     "requirements":"Создать профиль, указать реальные устройства/навыки, пройти отбор проекта; отдельные тесты могут требовать специальных счетов/устройств.",
     "payout":"Условия, сумму и график нужно проверить в правилах конкретного проекта и аккаунте; универсальный порог публично не подтверждён.",
     "risk":"Не выполнять тесты, требующие передачи паролей, PIN, одноразовых кодов или доступа к личным счетам. Не использовать собственные деньги для тестовых переводов без ясных письменных условий.",
     "url":"https://www.utest.com/projects?country=Poland&tab=all","evidence":"Официальная доска проектов uTest."},
    {"name":"RapidWorkers — микрозадания","type":"microtask","region":"200+ countries (проверить Польшу в аккаунте)","entry_cost":5,"time_score":2,"barrier_score":5,"payout_score":2,"fit_unknown_penalty":1,
     "summary":"Бесплатный вход; типичные задания описаны как $0.05–$0.30; минимум вывода $20; PayPal fee 4%, USDT network fee $1; обработка до 48 часов после вывода.",
     "requirements":"Проверить наличие заданий для Польши и доступность метода вывода до начала работы.",
     "payout":"Порог $20; PayPal 4% или USDT с сетевым сбором $1; время вывода до 48 часов после запроса.",
     "risk":"Мелкая оплата и возможный долгий набор порога; избегать заданий с фальшивыми отзывами, регистрациями ради бонусов, спамом и нарушением правил сторонних сервисов.",
     "url":"https://www.rapidworkers.io/for-workers/","evidence":"Официальная страница RapidWorkers для исполнителей."},
    {"name":"Clickworker — микрозадачи","type":"microtask","region":"Country and account dependent","entry_cost":4,"time_score":3,"barrier_score":3,"payout_score":3,"fit_unknown_penalty":2,
     "summary":"Порог для PayPal/SEPA/ACH обычно €/$10; для Payoneer и некоторых банковских переводов €/$20; доступность методов зависит от страны и аккаунта.",
     "requirements":"Проверить, открыт ли набор в Польше и доступен ли хотя бы один способ выплаты в личном аккаунте.",
     "payout":"PayPal 2%; SEPA EUR €0.18 за перевод; другие методы и дополнительные сборы зависят от аккаунта/провайдера.",
     "risk":"Публичная сравнительная страница поддержки обновлена недавно, но применимые условия необходимо сверить с личным аккаунтом и локальными условиями.",
     "url":"https://support.paidwork.com/academy/compare/paidwork-vs-clickworker","evidence":"Страница поддержки Paidwork с опубликованными условиями Clickworker; проверить первичные условия Clickworker перед работой."},
]

def score_route(route: dict) -> int:
    raw = route["time_score"] * 8 + route["barrier_score"] * 5 + route["payout_score"] * 5 + route["entry_cost"] * 2 - route.get("fit_unknown_penalty", 0) * 3
    return max(0, min(100, raw))

def rank_routes(routes=None) -> list[dict]:
    rows = [dict(item, score=score_route(item)) for item in (routes or ROUTES)]
    return sorted(rows, key=lambda x: (x["score"], x["time_score"], x["payout_score"]), reverse=True)

def render_quickwins(routes=None) -> str:
    lines = ["# MoneyAgent — короткие маршруты к первой выплате", "", f"Проверено: {CHECKED}. Это предварительный рейтинг по барьерам входа, скорости и условиям вывода, а не прогноз дохода.", "Ни один маршрут не гарантирует задания, допуск или выплату. Перед работой проверь доступность в своём аккаунте.", ""]
    for i, route in enumerate(rank_routes(routes), 1):
        lines.extend([f"## {i}. {route['name']}", f"- Скрининговый балл: {route['score' ]}/100", f"- Почему в списке: {route['summary']}", f"- Входные требования: {route['requirements']}", f"- Выплаты: {route['payout']}", f"- Риски: {route['risk']}", f"- Источник: {route['url']} ({route['evidence']})", ""])
    lines.extend(["## Порядок проверки", "1. Открыть бесплатную регистрацию/доску проектов и проверить доступность Польши.", "2. До выполнения задания проверить метод выплаты, порог, комиссию и правила принятия результата.", "3. Не платить за доступ, обучение, верификацию через посредника или разблокировку заданий.", "4. Не выполнять задания с фальшивыми отзывами, спамом, созданием фиктивных аккаунтов или передачей учётных данных.", "5. После первой реальной выплаты записать её через payout record; до этого не считать начисленный баланс доходом.", ""])
    return "\n".join(lines)