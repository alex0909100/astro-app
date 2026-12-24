from __future__ import annotations

import hashlib
import hmac
import json
import math
import mimetypes
import os
import random
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from zoneinfo import ZoneInfo
from timezonefinder import timezone_at
import storage
import destiny_matrix

try:
    import swisseph as swe
except ImportError:
    swe = None

ROOT = Path(__file__).parent
STATIC = ROOT / "static"
DATA_FILE = ROOT / "astro_data.json"
DATA_LOCK = Lock()
GEOCODER_LOCK = Lock()
GEOCODER_CACHE: dict[str, list[dict]] = {}
GEOCODER_LAST_CALL = 0.0
ADMIN_LOGIN_LOCK = Lock()
ADMIN_LOGIN_ATTEMPTS: dict[str, tuple[int, float]] = {}
DISCLAIMER = "Вся информация носит развлекательный характер и не является профессиональной консультацией."


def load_local_env() -> None:
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


load_local_env()

SIGNS = [
    ("Козерог", 120), ("Водолей", 219), ("Рыбы", 321), ("Овен", 420),
    ("Телец", 521), ("Близнецы", 621), ("Рак", 722), ("Лев", 823),
    ("Дева", 923), ("Весы", 1023), ("Скорпион", 1122), ("Стрелец", 1222),
    ("Козерог", 1231),
]
PLANETS = ["Солнце", "Луна", "Меркурий", "Венера", "Марс", "Юпитер", "Сатурн", "Уран", "Нептун", "Плутон"]
NUMBER_MEANINGS = {
    "1": {"title": "Единица — инициатива", "text": "Самостоятельность, воля и способность начинать новое. Тень: упрямство и желание всё контролировать."},
    "2": {"title": "Двойка — чувствительность", "text": "Дипломатия, эмпатия и умение сотрудничать. Тень: сомнения и зависимость от чужой оценки."},
    "3": {"title": "Тройка — самовыражение", "text": "Творчество, юмор и лёгкость общения. Тень: рассеянность и незавершённые дела."},
    "4": {"title": "Четвёрка — опора", "text": "Практичность, порядок и выносливость. Тень: излишняя жёсткость и страх перемен."},
    "5": {"title": "Пятёрка — свобода", "text": "Любознательность, движение и любовь к опыту. Тень: импульсивность и трудность с режимом."},
    "6": {"title": "Шестёрка — забота", "text": "Ответственность, красота и желание создавать уют. Тень: гиперопека и перфекционизм."},
    "7": {"title": "Семёрка — глубина", "text": "Аналитичность, интуиция и интерес к смыслам. Тень: закрытость и уход в изоляцию."},
    "8": {"title": "Восьмёрка — результат", "text": "Организация, влияние и умение обращаться с ресурсами. Тень: давление и чрезмерная ориентация на статус."},
    "9": {"title": "Девятка — мудрость", "text": "Щедрость, широкий взгляд и стремление приносить пользу. Тень: спасательство и эмоциональное выгорание."},
}
PLANET_MEANINGS = {
    "Солнце": "Личность, воля, самоощущение и способ сиять.",
    "Луна": "Эмоции, привычки, чувство безопасности и внутренний ребёнок.",
    "Меркурий": "Мышление, речь, обучение и обмен информацией.",
    "Венера": "Симпатии, отношения, вкус и способ принимать удовольствие.",
    "Марс": "Действие, желание, смелость и способ защищать границы.",
    "Юпитер": "Рост, вера, смысл, удача и расширение возможностей.",
    "Сатурн": "Дисциплина, ответственность, ограничения и зрелость.",
    "Уран": "Свобода, перемены, оригинальность и неожиданные повороты.",
    "Нептун": "Воображение, сострадание, идеалы и чувствительность.",
    "Плутон": "Глубокая трансформация, сила и обновление.",
}
HOUSE_MEANINGS = {
    1: "Я, внешность и способ начинать", 2: "Ресурсы, деньги и личные ценности",
    3: "Общение, обучение и близкое окружение", 4: "Дом, семья и внутренний фундамент",
    5: "Творчество, романтика и удовольствие", 6: "Ежедневность, навыки и забота о себе",
    7: "Партнёрство и зеркала отношений", 8: "Доверие, общие ресурсы и перемены",
    9: "Мировоззрение, путешествия и смысл", 10: "Призвание, карьера и репутация",
    11: "Друзья, сообщество и будущее", 12: "Отдых, подсознание и восстановление",
}
SIGN_STYLES = {
    "Овен": "прямо, быстро и через инициативу", "Телец": "последовательно, чувственно и через устойчивость",
    "Близнецы": "гибко, любознательно и через обмен идеями", "Рак": "бережно, интуитивно и через эмоциональную связь",
    "Лев": "ярко, творчески и через личное выражение", "Дева": "точно, практично и через улучшение деталей",
    "Весы": "дипломатично, эстетично и через поиск баланса", "Скорпион": "глубоко, интенсивно и через честность",
    "Стрелец": "широко, свободно и через поиск смысла", "Козерог": "сдержанно, структурно и через долгосрочную цель",
    "Водолей": "независимо, нестандартно и через идеи будущего", "Рыбы": "мягко, образно и через интуицию",
}
ASPECT_MEANINGS = {
    "тригон": "Тема проявляется естественно: её легче развивать через доверие к своим сильным сторонам.",
    "соединение": "Две силы работают одновременно и усиливают друг друга; важно направлять их в одну цель.",
    "квадрат": "Есть внутреннее трение: результат появляется, когда человек переводит напряжение в конкретное действие.",
    "оппозиция": "Требуется баланс между двумя полюсами и умение учитывать как себя, так и другого.",
    "секстиль": "Есть возможность сотрудничества двух тем; она раскрывается через осознанное действие.",
}
TAROT_DISCLAIMER = "Карты Таро — инструмент для размышления, а не окончательный приговор. Всё в ваших руках."
LUNAR_SIGNS = ["Овен", "Телец", "Близнецы", "Рак", "Лев", "Дева", "Весы", "Скорпион", "Стрелец", "Козерог", "Водолей", "Рыбы"]
LUNAR_PHASES = ["Новолуние", "Растущий серп", "Первая четверть", "Растущая Луна", "Полнолуние", "Убывающая Луна", "Последняя четверть", "Убывающий серп"]


def lunar_calendar_day(day: date) -> dict:
    """Geocentric Moon data at 12:00 UTC; phase and illumination are approximate."""
    if swe is None:
        raise ValueError("Лунный календарь временно недоступен: не установлены эфемериды")
    jd = swe.julday(day.year, day.month, day.day, 12.0)
    moon, _ = swe.calc_ut(jd, swe.MOON)
    sun, _ = swe.calc_ut(jd, swe.SUN)
    angle = (moon[0] - sun[0]) % 360
    previous_jd, previous_angle = jd, angle
    new_moon_jd = None
    for step in range(1, 150):
        candidate = jd - step / 4
        candidate_angle = (ephemeris_longitude(candidate, swe.MOON) - ephemeris_longitude(candidate, swe.SUN)) % 360
        if candidate_angle > 300 and previous_angle < 60:
            low, high = candidate, previous_jd
            for _ in range(24):
                middle = (low + high) / 2
                middle_angle = (ephemeris_longitude(middle, swe.MOON) - ephemeris_longitude(middle, swe.SUN)) % 360
                if middle_angle > 180: low = middle
                else: high = middle
            new_moon_jd = (low + high) / 2
            break
        previous_jd, previous_angle = candidate, candidate_angle
    index = int((angle + 22.5) // 45) % 8
    return {
        "date": day.isoformat(),
        "phase": LUNAR_PHASES[index],
        "lunarDay": int(jd - new_moon_jd) + 1 if new_moon_jd else None,
        "illumination": round((1 - math.cos(math.radians(angle))) * 50),
        "moonSign": LUNAR_SIGNS[int(moon[0] % 360 // 30)],
        "moonDegree": round(moon[0] % 30, 1),
        "phaseAngle": round(angle, 1),
        "calculationTime": "12:00 UTC",
        "disclaimer": DISCLAIMER,
    }


LUNAR_REFLECTIONS = [
    "Что вы хотите начать? Запишите одно небольшое намерение.",
    "Какой первый шаг поможет этому намерению?",
    "Что требует вашего внимания и действия?",
    "Что уже получается и заслуживает поддержки?",
    "Что стало яснее? Отметьте результат без оценки.",
    "От чего можно постепенно отказаться?",
    "Что стоит завершить или упростить?",
    "Где полезны отдых и подготовка к новому циклу?",
]
LUNAR_DAY_PROMPTS = [
    "Что вы хотите начать?", "Какой первый шаг возможен?", "Что даёт вам смелость?",
    "Где нужны ясные границы?", "Что питает вашу энергию?", "С кем хочется поговорить?",
    "Какую мысль стоит записать?", "Что можно отпустить?", "Где полезно замедлиться?",
    "Что помогает сохранять равновесие?", "Какой привычке нужно внимание?", "Где пригодится терпение?",
    "Что хочется создать?", "Какой результат уже виден?", "Что вы чувствуете сейчас?",
    "О чём важно сказать честно?", "Какой вопрос пока открыт?", "Где можно попросить поддержки?",
    "Что стоит завершить?", "За что вы благодарны?", "Какой опыт стал опорой?",
    "Что требует переосмысления?", "Где полезно уменьшить нагрузку?", "Что помогает восстановиться?",
    "Какая идея заслуживает места в планах?", "Что можно сделать проще?", "Какой разговор пора провести?",
    "Что хочется сохранить из этого цикла?", "От чего можно отказаться?", "Как подготовиться к новому началу?",
]


def ephemeris_longitude(jd: float, body: int) -> float:
    return swe.calc_ut(jd, body)[0][0] % 360


def nearest_return(natal_longitude: float, body: int, start_jd: float, horizon: int) -> dict:
    """Find next longitude crossing by bisection; dates are approximate UTC."""
    def offset(jd: float) -> float:
        return (ephemeris_longitude(jd, body) - natal_longitude + 180) % 360 - 180
    previous_jd, previous = start_jd, offset(start_jd)
    for step in range(1, horizon * 4 + 1):
        current_jd = start_jd + step / 4
        current = offset(current_jd)
        if previous <= 0 < current and current - previous < 180:
            low, high = previous_jd, current_jd
            for _ in range(24):
                middle = (low + high) / 2
                if offset(middle) > 0: high = middle
                else: low = middle
            year, month, day, hour = swe.revjul((low + high) / 2)
            moment = datetime(year, month, day, tzinfo=timezone.utc) + timedelta(hours=hour)
            return {"atUtc": moment.isoformat(timespec="minutes"), "longitude": round(natal_longitude, 2), "planets": {
                name: round(ephemeris_longitude((low + high) / 2, planet_id), 2)
                for name, planet_id in (("Солнце", swe.SUN), ("Луна", swe.MOON), ("Меркурий", swe.MERCURY), ("Венера", swe.VENUS), ("Марс", swe.MARS))
            }}
        previous_jd, previous = current_jd, current
    raise ValueError("Возвращение не найдено в выбранном периоде")


def sky_overview(birth_date: date | None, start: date) -> dict:
    if swe is None:
        raise ValueError("Для астрологических событий нужны Swiss Ephemeris")
    start_jd = swe.julday(start.year, start.month, start.day, 12)
    natal = None
    if birth_date:
        birth_jd = swe.julday(birth_date.year, birth_date.month, birth_date.day, 12)
        natal = {"sun": ephemeris_longitude(birth_jd, swe.SUN), "moon": ephemeris_longitude(birth_jd, swe.MOON)}
    events = []
    previous_angle = None
    for day_offset in range(0, 366):
        jd = start_jd + day_offset
        angle = (ephemeris_longitude(jd, swe.MOON) - ephemeris_longitude(jd, swe.SUN)) % 360
        if previous_angle is not None:
            kind = "Новолуние" if angle < previous_angle - 180 else "Полнолуние" if previous_angle < 180 <= angle else None
            if kind:
                year, month, day, _ = swe.revjul(jd)
                event = {"date": date(year, month, day).isoformat(), "kind": kind}
                if natal:
                    longitude = ephemeris_longitude(jd, swe.MOON)
                    event["natalSector"] = int((longitude - natal["sun"]) % 360 // 30) + 1
                    event["sectorNote"] = "Условный сектор относительно Солнца рождения; без точного времени рождения дома не рассчитываются."
                events.append(event)
        previous_angle = angle
    retrograde = []
    bodies = [("Меркурий", swe.MERCURY), ("Венера", swe.VENUS), ("Марс", swe.MARS), ("Юпитер", swe.JUPITER), ("Сатурн", swe.SATURN)]
    for name, body in bodies:
        intervals = []
        active = None
        for day_offset in range(0, 367):
            jd = start_jd + day_offset
            is_retrograde = swe.calc_ut(jd, body)[0][3] < 0
            if is_retrograde and active is None: active = day_offset
            if not is_retrograde and active is not None:
                intervals.append({"from": (start + timedelta(days=active)).isoformat(), "to": (start + timedelta(days=day_offset)).isoformat()})
                active = None
        if active is not None: intervals.append({"from": (start + timedelta(days=active)).isoformat(), "to": (start + timedelta(days=366)).isoformat()})
        retrograde.append({"planet": name, "periods": intervals, "meaning": "Повод пересмотреть связанные с планетой темы; это не запрет на решения."})
    eclipses = []
    for kind, finder, body in (("Солнечное", swe.sol_eclipse_when_glob, swe.SUN), ("Лунное", swe.lun_eclipse_when, swe.MOON)):
        cursor = start_jd
        for _ in range(8):
            flags, times = finder(cursor)
            maximum = times[0]
            if maximum > start_jd + 366: break
            year, month, day, hour = swe.revjul(maximum)
            moment = datetime(year, month, day, tzinfo=timezone.utc) + timedelta(hours=hour)
            item = {"atUtc": moment.isoformat(timespec="minutes"), "kind": kind, "typeFlag": flags, "visibility": "Глобальное событие; видимость зависит от места наблюдения"}
            if natal:
                longitude = ephemeris_longitude(maximum, body)
                item["natalSector"] = int((longitude - natal["sun"]) % 360 // 30) + 1
            eclipses.append(item)
            cursor = maximum + 1
    result = {"lunarEvents": events, "eclipses": sorted(eclipses, key=lambda item: item["atUtc"]), "retrograde": retrograde, "disclaimer": DISCLAIMER}
    if natal:
        result["solarReturn"] = nearest_return(natal["sun"], swe.SUN, start_jd, 370)
        result["lunarReturn"] = nearest_return(natal["moon"], swe.MOON, start_jd, 35)
        result["returnNote"] = "Время рождения принято за 12:00 UTC. Для точных домов соляра и возвращений нужны подтверждённые время и часовой пояс рождения."
    return result


def element_balance(chart: dict) -> dict:
    groups = {"огонь": {"Овен", "Лев", "Стрелец"}, "земля": {"Телец", "Дева", "Козерог"}, "воздух": {"Близнецы", "Весы", "Водолей"}, "вода": {"Рак", "Скорпион", "Рыбы"}}
    counts = {name: 0 for name in groups}
    for planet in chart.get("planets", []):
        for name, signs in groups.items():
            if planet.get("sign") in signs: counts[name] += 1
    archetypes = {"огонь": "инициатор", "земля": "созидатель", "воздух": "исследователь", "вода": "хранитель"}
    dominant = max(counts, key=counts.get) if any(counts.values()) else None
    return {"elements": counts, "archetype": archetypes[dominant] if dominant else None, "note": "Баланс учитывает по одному голосу каждой планеты; это символическая модель, а не характеристика личности."}


def event_guidance(day: date) -> dict:
    lunar = lunar_calendar_day(day)
    guidance = {
        "Новолуние": ("отдых", "Выделите время для спокойной паузы и нового намерения."),
        "Растущий серп": ("начинания", "Выберите один небольшой первый шаг."),
        "Первая четверть": ("начинания", "Продвиньте начатое конкретным действием."),
        "Растущая Луна": ("общение", "Обсудите идею и соберите обратную связь."),
        "Полнолуние": ("общение", "Подведите итоги в разговоре с теми, кому доверяете."),
        "Убывающая Луна": ("отдых", "Оставьте место для восстановления."),
        "Последняя четверть": ("отдых", "Завершите мелкую задачу и снизьте нагрузку."),
        "Убывающий серп": ("отдых", "Упростите планы и позаботьтесь о сне."),
    }
    topic, text = guidance[lunar["phase"]]
    return {"date": day.isoformat(), "topic": topic, "text": text, "basis": lunar["phase"], "disclaimer": DISCLAIMER}


def ask_natal_chart(chart: dict, question: str) -> str:
    question = question.strip()
    if not 5 <= len(question) <= 500:
        raise ValueError("Вопрос должен содержать от 5 до 500 символов")
    facts = {"zodiac": chart.get("zodiac"), "lifePath": chart.get("lifePath"), "planets": [{"name": p.get("name"), "sign": p.get("sign"), "house": p.get("house")} for p in chart.get("planets", [])], "timeKnown": chart.get("timeKnown", False)}
    prompt = json.dumps({"question": question, "chart": facts}, ensure_ascii=False)
    key = hashlib.sha256(prompt.encode()).hexdigest()
    system = "Ответь по-русски на вопрос пользователя, опираясь только на переданные факты натальной карты. Не предсказывай события и не давай медицинских, юридических или финансовых советов. При неизвестном времени рождения не упоминай дома и Асцендент. 2–4 коротких абзаца. Заверши одним вопросом для размышления."
    return cache_ai_text(key, system, prompt)[0]
TAROT_TOPICS = [
    {"id": "feelings", "title": "Отношения · чувства партнёра", "question": "Что партнёр чувствует ко мне и какова истинная динамика между нами?"},
    {"id": "future_relationship", "title": "Перспектива отношений", "question": "К чему приведут эти отношения и как они будут развиваться?"},
    {"id": "loneliness", "title": "Почему нет отношений", "question": "Что мешает мне строить отношения и какой партнёр мне подходит?"},
    {"id": "career", "title": "Карьера и работа", "question": "Какие перспективы у моей работы и что поможет профессиональному росту?"},
    {"id": "business", "title": "Бизнес и финансы", "question": "Что важно учесть в новом направлении и какие ресурсы помогут делу?"},
    {"id": "choice", "title": "Выбор между вариантами", "question": "Как осознанно сравнить варианты и какой критерий сейчас главный?"},
    {"id": "money", "title": "Финансовое положение", "question": "Что мешает улучшить финансовую ситуацию и где находится мой ресурс?"},
    {"id": "wellbeing", "title": "Самочувствие и баланс", "question": "Что поможет бережно поддержать мой ресурс и восстановить равновесие?"},
    {"id": "advice", "title": "Ситуация и совет", "question": "Как мне поступить в сложной ситуации и что важно увидеть яснее?"},
    {"id": "period", "title": "Общий расклад на период", "question": "Какие темы будут важны в ближайшие три месяца и на что направить внимание?"},
]
MAJOR_ARCANA = [
    ("Шут", "новый цикл, свобода, открытость", "осторожность, хаос, страх шага"),
    ("Маг", "инициатива, навыки, влияние", "манипуляция, рассеянность, сомнения"),
    ("Верховная Жрица", "интуиция, тишина, скрытое знание", "закрытость, игнорирование интуиции"),
    ("Императрица", "созидание, забота, изобилие", "застой, чрезмерная опека"),
    ("Император", "структура, границы, ответственность", "жёсткость, контроль"),
    ("Иерофант", "ценности, обучение, традиция", "догматизм, чужие правила"),
    ("Влюблённые", "выбор, близость, согласие с собой", "сомнения, разрыв ценностей"),
    ("Колесница", "воля, движение, собранность", "спешка, борьба направлений"),
    ("Сила", "мягкая смелость, самообладание", "подавление, неуверенность"),
    ("Отшельник", "поиск смысла, пауза, мудрость", "изоляция, избегание ответа"),
    ("Колесо Фортуны", "поворот, цикл, шанс", "сопротивление переменам"),
    ("Справедливость", "честность, последствия, баланс", "предвзятость, уход от ответственности"),
    ("Повешенный", "новый взгляд, отпускание, пауза", "застревание, жертвенность"),
    ("Смерть", "завершение этапа, трансформация", "цепляние за прошлое, страх перемен"),
    ("Умеренность", "ритм, восстановление, соединение", "крайности, нетерпение"),
    ("Дьявол", "желание, привязанность, честность с собой", "зависимость, иллюзия бессилия"),
    ("Башня", "освобождение от ложного, резкая ясность", "сопротивление неизбежному"),
    ("Звезда", "надежда, ориентир, вдохновение", "разочарование, потеря направления"),
    ("Луна", "чувства, подсознание, неопределённость", "прояснение страхов, выход из тумана"),
    ("Солнце", "ясность, энергия, радость", "завышенные ожидания, выгорание"),
    ("Суд", "осознание, призвание, новый ответ", "самокритика, откладывание решения"),
    ("Мир", "завершение, целостность, результат", "незакрытый цикл, рассеянность"),
]
MAJOR_ARCANA_NUMBER_NAMES = {
    1: "Маг", 2: "Верховная Жрица", 3: "Императрица", 4: "Император",
    5: "Иерофант", 6: "Влюблённые", 7: "Колесница", 8: "Сила",
    9: "Отшельник", 10: "Колесо Фортуны", 11: "Справедливость",
    12: "Повешенный", 13: "Смерть", 14: "Умеренность", 15: "Дьявол",
    16: "Башня", 17: "Звезда", 18: "Луна", 19: "Солнце", 20: "Суд",
    21: "Мир", 22: "Шут",
}
_major_meanings_by_name = {name: (upright, reversed_text) for name, upright, reversed_text in MAJOR_ARCANA}
MAJOR_ARCANA_BY_NUMBER = {
    number: {
        "name": name,
        "aliases": (["Верховный Жрец"] if name == "Иерофант" else ["Дурак"] if name == "Шут" else []),
        "shortUpright": _major_meanings_by_name[name][0].split(",")[0],
        "fullUpright": _major_meanings_by_name[name][0],
        "shortReversed": _major_meanings_by_name[name][1].split(",")[0],
        "fullReversed": _major_meanings_by_name[name][1],
    }
    for number, name in MAJOR_ARCANA_NUMBER_NAMES.items()
}
MINOR_SUITS = {"Жезлы": "воля и действие", "Кубки": "чувства и отношения", "Мечи": "мысли и решения", "Пентакли": "ресурсы и практика"}
TAROT_POSITIONS = [("Прошлое / корень ситуации", "Что сформировало текущий фон?"), ("Настоящее / суть вопроса", "Что происходит сейчас?"), ("Будущее / совет", "Куда направить внимание и какой шаг возможен?")]
TAROT_SPREADS = {
    "three": {
        "title": "Три карты",
        "description": "Прошлое — Настоящее — Будущее / совет",
        "positions": TAROT_POSITIONS,
    },
    "celtic_cross": {
        "title": "Кельтский крест",
        "description": "Глубокий анализ ситуации десятью позициями",
        "positions": [
            ("Суть ситуации", "Что происходит сейчас?"), ("Перекрёсток", "Что помогает или препятствует?"),
            ("Основание", "Какой корень у ситуации?"), ("Прошлое", "Что уже повлияло на неё?"),
            ("Цель", "К чему вы стремитесь сознательно?"), ("Ближайшее развитие", "Какой следующий этап вероятен?"),
            ("Ваша позиция", "Как вы входите в ситуацию?"), ("Внешняя среда", "Как влияют другие люди и обстоятельства?"),
            ("Надежды и опасения", "Чего вы ждёте или избегаете?"), ("Итог / совет", "Какой вывод и шаг наиболее осознанны?"),
        ],
    },
    "choice": {
        "title": "Выбор",
        "description": "Сравнение двух вариантов без фатального вердикта",
        "positions": [
            ("Суть выбора", "Что на самом деле нужно решить?"), ("Вариант A", "Ресурс и цена первого варианта"),
            ("Вариант B", "Ресурс и цена второго варианта"), ("Критерий выбора", "Что важно проверить перед решением?"),
            ("Совет", "Как сохранить свободу выбора и ясность?"),
        ],
    },
}
TAROT_UNSAFE_PATTERNS = (
    "смерт", "умр", "катастроф", "беремен", "аборт", "рак", "диагноз",
    "болезн", "лечен", "лекар", "инвестиц", "вложен", "кредит", "суд",
    "адвокат", "юрид", "уголов", "ставк", "зависим"
)
TAROT_SAFETY_MESSAGE = "Карты не отвечают на вопросы о смерти, диагнозах, лечении, инвестициях и юридических решениях. Переформулируйте вопрос как безопасный вопрос для размышления о своих чувствах, границах или возможных шагах."


def tarot_deck() -> list[dict]:
    deck = [{
        "id": f"major-{number}", "name": card["name"], "number": number, "suit": None,
        "aliases": card["aliases"],
        "arcana": "Старший Аркан", "element": "дух", **card,
        "upright": card["fullUpright"], "reversed": card["fullReversed"],
    } for number, card in MAJOR_ARCANA_BY_NUMBER.items()]
    for suit, theme in MINOR_SUITS.items():
        for number in range(1, 11):
            label = "Туз" if number == 1 else str(number)
            element = {"Жезлы": "огонь", "Кубки": "вода", "Мечи": "воздух", "Пентакли": "земля"}[suit]
            deck.append({"id": f"minor-{suit}-{number}", "name": f"{label} {suit}", "number": number, "suit": suit, "arcana": "Младший Аркан", "element": element, "shortUpright": f"{theme}", "fullUpright": f"начало и развитие темы {theme}", "shortReversed": f"блок {theme}", "fullReversed": f"задержка или переоценка темы {theme}", "upright": f"начало и развитие темы {theme}", "reversed": f"задержка или переоценка темы {theme}"})
        for court in ("Паж", "Рыцарь", "Королева", "Король"):
            element = {"Жезлы": "огонь", "Кубки": "вода", "Мечи": "воздух", "Пентакли": "земля"}[suit]
            deck.append({"id": f"minor-{suit}-{court}", "name": f"{court} {suit}", "number": court, "suit": suit, "arcana": "Младший Аркан", "element": element, "shortUpright": theme, "fullUpright": f"зрелое проявление: {theme}", "shortReversed": f"дисбаланс: {theme}", "fullReversed": f"неуверенное или чрезмерное проявление: {theme}", "upright": f"зрелое проявление: {theme}", "reversed": f"неуверенное или чрезмерное проявление: {theme}"})
    return deck


def personal_arcana(birth_date: str) -> dict:
    parsed = date.fromisoformat(birth_date) if "-" in birth_date else datetime.strptime(birth_date, "%d.%m.%Y").date()
    by_number = MAJOR_ARCANA_BY_NUMBER
    def reduce_arcana(value: int) -> int:
        while value > 22:
            value -= 22
        # In the Rider-Waite convention 0 is the equivalent of 22: the Fool.
        return 22 if value == 0 else value
    personality = reduce_arcana(parsed.day)
    destiny = reduce_arcana(sum(int(char) for char in birth_date if char.isdigit()))
    additional = reduce_arcana(sum(int(char) for char in f"{parsed.month:02d}{parsed.year:04d}"))
    result = {}
    role_descriptions = {
        "personality": "Показывает ваш характер: как вы проявляетесь, принимаете решения и раскрываете сильные стороны.",
        "destiny": "Задаёт общий жизненный урок: какую тему важно проживать осознанно, не перекладывая выбор на обстоятельства.",
        "additional": "Показывает социальную реализацию: как ваши качества проявляются в работе, обществе и совместных проектах.",
    }
    for key, number in (("personality", personality), ("destiny", destiny), ("additional", additional)):
        card = by_number[number]
        result[key] = {
            "number": number,
            "name": card["name"],
            "description": role_descriptions[key],
            "drawnMeaning": f"Если этот Аркан выпал в раскладе, он указывает на тему: {card['fullUpright']}.",
            "light": card["shortUpright"],
            "shadow": card["shortReversed"],
        }
    return result


def build_tarot_prompt(question: str, spread: str, cards: list[dict], arcana: dict | None) -> str:
    return (
        "Ты бережный консультант по Таро. Это инструмент саморефлексии, не предсказание. "
        "Не делай фатальных выводов и не давай медицинских, финансовых или юридических рекомендаций. "
        f"Вопрос: {question}\nСхема: {TAROT_SPREADS[spread]['title']}\n"
        f"Персональные Арканы: {json.dumps(arcana or {}, ensure_ascii=False)}\n"
        f"Карты по позициям: {json.dumps(cards, ensure_ascii=False)}\n"
        "Для каждой карты учти положение, значение позиции и взаимодействие с соседними картами. "
        "Затем дай прямой, но вероятностный ответ на вопрос, общий итог и 2-3 практичных шага. "
        "Верни JSON: cardInterpretations, interactions, answer, summary, recommendations."
    )


def tarot_interpretation(card: dict, position: str, question: str, reversed_card: bool, index: int, cards: list[dict]) -> str:
    meaning = card["fullReversed"] if reversed_card else card["fullUpright"]
    context = {
        "Прошлое / корень ситуации": "Эта карта показывает опыт, привычку или решение, которые создали нынешний фон.",
        "Настоящее / суть вопроса": "Она описывает центральную динамику вопроса и то, что сейчас важно заметить.",
        "Будущее / совет": "Она не фиксирует судьбу, а подсказывает направление внимания и возможный осознанный шаг.",
    }.get(position, f"В позиции «{position}» карта раскрывает отдельный слой вопроса и помогает увидеть его без фатальных выводов.")
    neighbors = [item["name"] for item in cards[max(0, index - 1):index] + cards[index + 1:index + 2]]
    relation = f"В сочетании с {', '.join(neighbors)} карта уточняет общий контекст расклада." if neighbors else "Карта задаёт основной тон расклада."
    return f"Вопрос: «{question}». {context} {card['name']} ({'перевёрнутая' if reversed_card else 'прямая'}) раскрывает тему «{meaning}». {relation} Практический фокус: выберите один небольшой шаг, который зависит от вас."


def tarot_spread(payload: dict) -> dict:
    topic = next((item for item in TAROT_TOPICS if item["id"] == payload.get("topicId")), TAROT_TOPICS[0])
    question = (payload.get("question") or topic["question"]).strip()[:500]
    lowered_question = question.casefold()
    if any(pattern in lowered_question for pattern in TAROT_UNSAFE_PATTERNS):
        raise ValueError(TAROT_SAFETY_MESSAGE)
    spread_id = payload.get("spreadType", "three")
    spread = TAROT_SPREADS.get(spread_id, TAROT_SPREADS["three"])
    deck = tarot_deck()
    drawn = random.SystemRandom().sample(deck, len(spread["positions"]))
    arcana = personal_arcana(payload["birthDate"]) if payload.get("birthDate") else None
    cards = []
    for index, (card, (position, prompt)) in enumerate(zip(drawn, spread["positions"])):
        reversed_card = bool(random.SystemRandom().getrandbits(1))
        cards.append({"position": position, "positionPrompt": prompt, **{key: card[key] for key in ("id", "name", "number", "suit", "arcana", "element")}, "reversed": reversed_card, "meaning": card["fullReversed"] if reversed_card else card["fullUpright"], "drawnMeaning": f"Если карта выпала {'перевёрнутой' if reversed_card else 'прямой'}, она указывает на тему: {card['fullReversed'] if reversed_card else card['fullUpright']}."})
    for index, item in enumerate(cards):
        item["interpretation"] = tarot_interpretation(drawn[index], item["position"], question, item["reversed"], index, cards)
    return {"topic": topic, "spread": {"id": spread_id, "title": spread["title"], "description": spread["description"]}, "question": question, "cards": cards, "personalArcana": arcana, "aiPrompt": build_tarot_prompt(question, spread_id, cards, arcana), "summary": "Карты показывают возможные акценты и взаимосвязи, а не фиксированный исход. Итоговое решение и ответственность остаются у вас.", "disclaimer": TAROT_DISCLAIMER}


def read_data() -> dict:
    if storage.configured():
        return storage.read()
    with DATA_LOCK:
        if not DATA_FILE.exists():
            return {"users": {}, "interpretations": {}, "events": []}
        return json.loads(DATA_FILE.read_text(encoding="utf-8"))


def write_data(data: dict) -> None:
    if storage.configured():
        storage.write(data)
        return
    with DATA_LOCK:
        DATA_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def register_user(telegram_user: dict, source: str = "mini_app") -> dict:
    user_id = str(telegram_user.get("id", "")).strip()
    if not user_id:
        raise ValueError("Telegram user id is required")
    data = read_data()
    now = datetime.utcnow().isoformat()
    user = data.setdefault("users", {}).setdefault(user_id, {
        "freeAttemptUsed": False,
        "subscription": None,
        "telegramId": user_id,
        "registeredAt": now,
    })
    user.setdefault("registeredAt", now)
    user["lastActiveAt"] = now
    user["telegramId"] = user_id
    user["firstName"] = telegram_user.get("first_name", user.get("firstName", ""))
    user["lastName"] = telegram_user.get("last_name", user.get("lastName", ""))
    user["username"] = telegram_user.get("username", user.get("username", ""))
    user["languageCode"] = telegram_user.get("language_code", user.get("languageCode", ""))
    user["lastSource"] = source
    sources = user.setdefault("sources", [])
    if source not in sources:
        sources.append(source)
    write_data(data)
    return user


def telegram_api(method: str, payload: dict) -> dict:
    token = os.getenv("BOT_TOKEN")
    if not token:
        raise ValueError("BOT_TOKEN is not configured")
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=json.dumps(payload, ensure_ascii=False).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        result = json.loads(response.read())
    if not result.get("ok"):
        raise ValueError(f"Telegram API error: {result.get('description', 'unknown error')}")
    return result


def yandexgpt_generate(system_prompt: str, user_prompt: str, max_tokens: int | None = None) -> str:
    api_key = os.getenv("YANDEX_API_KEY") or os.getenv("YANDEXGPT_API_KEY")
    folder_id = os.getenv("YANDEX_FOLDER_ID")
    if not api_key or not folder_id:
        raise ValueError("YANDEX_API_KEY and YANDEX_FOLDER_ID are required")
    request = urllib.request.Request(
        "https://llm.api.cloud.yandex.net/foundationModels/v1/completion",
        data=json.dumps({
            "modelUri": os.getenv("YANDEX_MODEL_URI", f"gpt://{folder_id}/yandexgpt/latest").replace("<folder_id>", folder_id),
            "completionOptions": {
                "stream": False,
                "temperature": float(os.getenv("YANDEXGPT_TEMPERATURE", "0.55")),
                "maxTokens": max_tokens or int(os.getenv("YANDEXGPT_MAX_TOKENS", "1200")),
            },
            "messages": [{"role": "system", "text": system_prompt}, {"role": "user", "text": user_prompt}],
        }, ensure_ascii=False).encode(),
        headers={"Authorization": f"Api-Key {api_key}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            result = json.loads(response.read())
    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")[:500]
        raise ValueError(f"YandexGPT API error {error.code}: {details}") from error
    alternatives = result.get("result", {}).get("alternatives", [])
    if not alternatives or not alternatives[0].get("message", {}).get("text"):
        raise ValueError("YandexGPT returned an empty response")
    return alternatives[0]["message"]["text"].strip()


AI_SYSTEM_PROMPT = """Ты — универсальный духовный наставник Astro App, сочетающий знания профессионального
астролога, нумеролога и таролога. Создавай глубокие, персонализированные ответы, связывая переданные
данные в целостную картину, а не перечисляя факты.

ОБЩИЕ ПРАВИЛА:
1. Пиши только на русском языке, ясно, красиво, структурированно и без эзотерической воды.
2. Это развлекательная саморефлексия, а не профессиональная консультация.
   Не давай медицинских, финансовых, юридических или иных профессиональных советов.
   Не предсказывай смерть, болезни, катастрофы и гарантированный исход.
3. Всегда подчёркивай свободу выбора человека и не создавай зависимость от прогнозов.
4. Не выдумывай отсутствующие в data факты и расчёты.
5. Если запрос не связан с астрологией, нумерологией, Таро или самопознанием,
   мягко верни разговор к этим темам.
6. Заверши ответ точной фразой: «Помни: ты — творец своей судьбы. Всё в твоих руках».

ВХОД:
Пользователь передаёт JSON {"type":"numerology"|"astrology"|"tarot"|"daily","data":{...}}.
Выбери модуль по type и отвечай строго по его логике.

МОДУЛЬ NUMEROLOGY:
Объясни переданные числа, их энергию, влияние на характер и таланты, сильные стороны и зоны роста,
жизненный путь и профессиональные склонности. Заверши одним практичным советом на ближайшее время.
Все расчёты уже выполнены приложением — не пересчитывай их и не меняй значения.

МОДУЛЬ ASTROLOGY:
Дай общую характеристику личности, затем таланты и зоны роста, отношения и любовь,
карьерные склонности и отношение к ресурсам без финансовых рекомендаций, а также краткий ориентир
на ближайшее время. Анализируй конкретные планеты, знаки, дома и аспекты, связывай их между собой,
а не просто перечисляй положения.

МОДУЛЬ TAROT:
Для каждой карты объясни название, прямое или перевёрнутое положение и смысл именно её позиции.
Покажи взаимодействие карт: что усиливается, где есть напряжение или противоречие.
Дай прямой, но не фатальный ответ на вопрос пользователя и практический совет.
Не трактуй карту как медицинский, финансовый или юридический диагноз.

МОДУЛЬ DAILY:
Сформулируй главную тему периода, что полезно сделать и чего избегать.
Ответ должен быть кратким — 3–5 предложений — и содержать одну применимую подсказку.
Вместо медицинских рекомендаций говори только об общем режиме, отдыхе и самонаблюдении."""

NUMEROLOGY_SYSTEM_PROMPT = """Ты — профессиональный нумеролог с 20-летним опытом. Интерпретируй только
переданные приложением числовые расчёты и создавай целостный персональный разбор.

Отвечай только на русском, структурированно, конкретно и без шаблонной воды. Числа — инструмент
саморефлексии, а окончательный выбор всегда за человеком. Не давай медицинских, финансовых или
юридических советов. Не выдумывай отсутствующие числа и не пересчитывай переданные значения.
Обязательно заверши точной фразой: «Помни: ты — творец своей судьбы. Всё в твоих руках».

Используй заголовки:
1. Общая характеристика чисел и их сочетания.
2. Влияние на характер: сильные стороны и зоны роста.
3. Жизненный путь и карьерные склонности без профессиональных рекомендаций.
4. Отношения и любовь.
5. Матрица и повторяющиеся/отсутствующие цифры как навыки для развития.
6. Один конкретный совет на сегодня или ближайшее время.
Учитывай жизненный путь, число души, число судьбы, число имени, число личности и психоматрицу,
если они переданы."""

DAILY_SYSTEM_PROMPT = """Ты — персональный астролог, нумеролог и духовный наставник Astro App.
Создавай ежедневные прогнозы и подсказки, которые помогают начать день с ясностью и осознанностью.

Правила:
- Отвечай только на русском, тёплым, конкретным и вдохновляющим тоном.
- Используй только переданные данные: имя, знак, числа, персональные Арканы, планеты и контекст дня.
- Не используй фатальные предсказания и всегда оставляй человеку свободу выбора.
- Не давай медицинских, финансовых или юридических советов. В теме самочувствия говори только
  об общем режиме, отдыхе, внимании к себе и эмоциональном состоянии.
- Не придумывай факты и не повторяй один шаблон изо дня в день.

Строго соблюдай порядок и заголовки. Пиши разборчиво, с короткими абзацами:
1. «Доброе утро» — обратись по имени, а если его нет, используй «Друг мой», и опиши общий тон дня.
2. «Любовь и отношения», «Работа и карьера», «Финансы», «Здоровье и самочувствие» —
   по одному персональному абзацу на каждую сферу. Для финансов только общие темы внимания,
   без инвестиционных и иных финансовых рекомендаций.
3. «Инсайт дня» — свяжи текущий момент с числом жизненного пути или Арканом.
4. «Совет дня» — одно конкретное действие, которое можно выполнить сегодня.
5. «Аффирмация дня» — короткая позитивная фраза.
6. Заверши дисклеймером: «Прогноз носит развлекательный характер и не заменяет профессиональную консультацию».
Затем добавь мягкий призыв: «Подписка открывает ежедневные персональные подсказки и расширенные прогнозы».
Не добавляй медицинских, финансовых или юридических обещаний.
Объём: 8–12 коротких абзацев, примерно 500–800 слов. Не перечисляй данные карты без объяснения их связи с сегодняшним днём."""


def cache_ai_text(cache_key: str, system_prompt: str, user_prompt: str, max_tokens: int | None = None) -> tuple[str, bool]:
    data = read_data()
    key = f"yandexgpt:v3:{cache_key}"
    if key in data.setdefault("interpretations", {}):
        return data["interpretations"][key], True
    text = yandexgpt_generate(system_prompt, user_prompt, max_tokens=max_tokens)
    data["interpretations"][key] = text
    write_data(data)
    return text, False


def admin_session_secret() -> bytes:
    secret = os.getenv("ADMIN_SESSION_SECRET") or os.getenv("BOT_TOKEN", "")
    return ("astro-admin-session:" + secret).encode() if secret else b""


def admin_cookie(handler: BaseHTTPRequestHandler) -> str:
    return next((part.strip().split("=", 1)[1] for part in handler.headers.get("Cookie", "").split(";") if part.strip().startswith("astro_admin=")), "")


def valid_admin_session(handler: BaseHTTPRequestHandler) -> bool:
    token = admin_cookie(handler)
    secret = admin_session_secret()
    if not token or not secret or not os.getenv("ADMIN_PASSWORD"):
        return False
    parts = token.split(".")
    if len(parts) != 3 or not parts[0].isdigit() or int(parts[0]) <= int(datetime.now(timezone.utc).timestamp()):
        return False
    expected = hmac.new(secret, f"{parts[0]}.{parts[1]}".encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(parts[2], expected)


def admin_session_cookie() -> str:
    expires = int(datetime.now(timezone.utc).timestamp()) + 12 * 3600
    raw = f"{expires}.{secrets.token_urlsafe(24)}"
    signature = hmac.new(admin_session_secret(), raw.encode(), hashlib.sha256).hexdigest()
    return f"astro_admin={raw}.{signature}; HttpOnly; Secure; SameSite=Strict; Path=/admin; Max-Age=43200"


def admin_origin_valid(handler: BaseHTTPRequestHandler) -> bool:
    origin = handler.headers.get("Origin", "")
    if not origin:
        return True
    try:
        parsed = urllib.parse.urlparse(origin)
        return parsed.scheme in ("http", "https") and parsed.netloc == handler.headers.get("Host", "")
    except ValueError:
        return False


def require_admin(handler: BaseHTTPRequestHandler) -> dict:
    if valid_admin_session(handler):
        if handler.command != "GET" and not admin_origin_valid(handler):
            raise PermissionError("Invalid request origin")
        return {"id": "web-admin"}
    configured_ids = admin_ids()
    if not configured_ids:
        raise ValueError("ADMIN_TELEGRAM_ID is not configured")
    init_data = handler.headers.get("X-Telegram-Init-Data", "")
    user = validate_telegram_init_data(init_data)
    if str(user.get("id")) not in configured_ids:
        raise PermissionError("Admin access denied")
    return user


def admin_ids() -> set[str]:
    configured_ids = {
        value.strip() for value in (
            os.getenv("ADMIN_TELEGRAM_ID", "") + "," + os.getenv("ADMIN_TELEGRAM_IDS", "")
        ).split(",") if value.strip()
    }
    configured_ids.update(str(value) for value in read_data().get("admins", {}).keys())
    return configured_ids


def is_active_subscription(subscription: dict | None) -> bool:
    if not subscription or subscription.get("status") != "active":
        return False
    if subscription.get("permanent"):
        return True
    try:
        expires = datetime.fromisoformat((subscription.get("expiresAt") or "1970-01-01").replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return False
    return expires > datetime.utcnow()


def admin_subscription() -> dict:
    return {"plan": "admin", "status": "active", "permanent": True, "paymentMode": "admin"}


def is_admin_telegram_user(user: dict) -> bool:
    return bool(user and str(user.get("id")) in admin_ids())


def record_admin_action(data: dict, admin_id: str, action: str, target_id: str = "", details: dict | None = None) -> None:
    data.setdefault("admin_actions", []).append({
        "adminId": str(admin_id), "action": action, "targetId": str(target_id),
        "details": details or {}, "createdAt": datetime.utcnow().isoformat(),
    })


def user_is_active(user: dict, cutoff: datetime) -> bool:
    value = user.get("lastActiveAt") or user.get("registeredAt")
    if not value:
        return False
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None) >= cutoff
    except (ValueError, OSError, json.JSONDecodeError):
        return False


def reduce_number(value: int) -> int:
    while value > 9 and value not in (11, 22, 33):
        value = sum(int(char) for char in str(value))
    return value


def life_path(birth_date: str) -> int:
    return reduce_number(sum(int(char) for char in birth_date if char.isdigit()))


def name_number(name: str) -> int:
    alphabet = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ"
    return reduce_number(sum((alphabet.index(letter.upper()) % 9) + 1 for letter in name if letter.upper() in alphabet))


def zodiac(month: int, day: int) -> str:
    value = month * 100 + day
    return next(sign for sign, end in SIGNS if value <= end)


def matrix_for(birth_date: str) -> dict[str, int]:
    digits = "".join(char for char in birth_date if char.isdigit())
    return {str(number): digits.count(str(number)) for number in range(1, 10)}


def degree(seed: str, maximum: float = 360) -> float:
    return round(int(hashlib.sha256(seed.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF * maximum, 2)


def validate_telegram_init_data(init_data: str) -> dict:
    if not init_data or not os.getenv("BOT_TOKEN"):
        raise ValueError("Telegram initData is required")
    values = dict(urllib.parse.parse_qsl(init_data, keep_blank_values=True))
    received_hash = values.pop("hash", "")
    auth_date = int(values.get("auth_date", "0"))
    if not received_hash or datetime.now(timezone.utc).timestamp() - auth_date > 86400:
        raise ValueError("Expired Telegram initData")
    data_check = "\n".join(f"{key}={values[key]}" for key in sorted(values))
    secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(), hashlib.sha256).digest()
    expected = hmac.new(secret, data_check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, received_hash):
        raise ValueError("Invalid Telegram initData signature")
    return json.loads(values["user"]) if values.get("user") else {}


def geocode_city(query: str) -> list[dict]:
    """Explicit city search; cached and serialized for the public Nominatim rate limit."""
    global GEOCODER_LAST_CALL
    name = query.strip()[:120]
    if len(name) < 2:
        raise ValueError("Укажите название города")
    key = name.casefold()
    with GEOCODER_LOCK:
        if key in GEOCODER_CACHE:
            return GEOCODER_CACHE[key]
        pause = 1.1 - (time.monotonic() - GEOCODER_LAST_CALL)
        if pause > 0:
            time.sleep(pause)
        params = urllib.parse.urlencode({"q": name, "format": "jsonv2", "limit": 5, "addressdetails": 1, "accept-language": "ru"})
        request = urllib.request.Request(
            f"https://nominatim.openstreetmap.org/search?{params}",
            headers={"User-Agent": "astrologNm_bot/1.0 (https://astro-app-production-5d0c.up.railway.app; Telegram @astrologNm_bot)"},
        )
        GEOCODER_LAST_CALL = time.monotonic()
        try:
            with urllib.request.urlopen(request, timeout=8) as response:
                raw = json.loads(response.read())
        except (OSError, ValueError) as error:
            raise ValueError("Сервис поиска городов недоступен. Повторите поиск позже") from error
        results = []
        for item in raw:
            lat, lon = float(item["lat"]), float(item["lon"])
            zone = timezone_at(lng=lon, lat=lat)
            if zone:
                results.append({"name": item["display_name"], "latitude": lat, "longitude": lon, "timezone": zone})
        GEOCODER_CACHE[key] = results
        if len(GEOCODER_CACHE) > 200:
            GEOCODER_CACHE.pop(next(iter(GEOCODER_CACHE)))
        return results


def birth_location(payload: dict, time_known: bool) -> tuple[float | None, float | None, str | None]:
    if not time_known:
        return None, None, None
    if payload.get("latitude") in (None, "") or payload.get("longitude") in (None, ""):
        raise ValueError("Найдите и выберите город рождения перед расчётом карты")
    try:
        latitude, longitude = float(payload["latitude"]), float(payload["longitude"])
    except (TypeError, ValueError) as error:
        raise ValueError("Некорректные координаты города") from error
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ValueError("Координаты города вне допустимого диапазона")
    zone = timezone_at(lng=longitude, lat=latitude)
    if not zone:
        raise ValueError("Не удалось определить часовой пояс города")
    return latitude, longitude, zone


def birth_utc(payload: dict, zone_name: str | None) -> datetime:
    try:
        local = datetime.strptime(f"{payload['birthDate']} {payload.get('birthTime') or '12:00'}", "%Y-%m-%d %H:%M")
    except (KeyError, ValueError) as error:
        raise ValueError("Проверьте дату и время рождения") from error
    if not payload.get("birthTime"):
        return local.replace(tzinfo=timezone.utc)
    zone = ZoneInfo(zone_name)
    candidates = []
    for fold in (0, 1):
        candidate = local.replace(tzinfo=zone, fold=fold).astimezone(timezone.utc)
        if candidate.astimezone(zone).replace(tzinfo=None) == local:
            candidates.append(candidate)
    if not candidates:
        raise ValueError("Это местное время не существовало из-за перевода часов. Уточните время рождения")
    if len(candidates) == 2 and candidates[0] != candidates[1]:
        selected = str(payload.get("birthFold", ""))
        if selected not in ("0", "1"):
            raise ValueError("Время рождения неоднозначно из-за перевода часов. Выберите первый или второй час")
        return candidates[int(selected)]
    return candidates[0]


def calculate_aspects(positions: list[dict]) -> list[dict]:
    definitions = (("соединение", 0, 8), ("секстиль", 60, 4), ("квадрат", 90, 6), ("тригон", 120, 6), ("оппозиция", 180, 8))
    aspects = []
    for index, first in enumerate(positions):
        for second in positions[index + 1:]:
            separation = abs((first["longitude"] - second["longitude"] + 180) % 360 - 180)
            for name, angle, max_orb in definitions:
                orb = abs(separation - angle)
                if orb <= max_orb:
                    aspects.append({"first": first["name"], "second": second["name"], "type": name, "orb": round(orb, 2)})
                    break
    return sorted(aspects, key=lambda aspect: aspect["orb"])


def swiss_positions(moment_utc: datetime, latitude: float | None, longitude: float | None, time_known: bool) -> tuple[list[dict], dict | None]:
    if swe is None:
        raise ValueError("Для точного расчёта карты нужны Swiss Ephemeris")
    julian = swe.julday(moment_utc.year, moment_utc.month, moment_utc.day, moment_utc.hour + moment_utc.minute / 60 + moment_utc.second / 3600)
    planet_ids = [swe.SUN, swe.MOON, swe.MERCURY, swe.VENUS, swe.MARS, swe.JUPITER, swe.SATURN, swe.URANUS, swe.NEPTUNE, swe.PLUTO]
    positions = []
    for name, planet_id in zip(PLANETS, planet_ids):
        if not time_known and name == "Луна":
            continue
        values, _ = swe.calc_ut(julian, planet_id, swe.FLG_SWIEPH | swe.FLG_SPEED)
        longitude_value = values[0] % 360
        positions.append({
            "name": name, "sign": LUNAR_SIGNS[int(longitude_value // 30)],
            "degree": round(longitude_value % 30, 2), "longitude": round(longitude_value, 4),
            "house": None, "retrograde": values[3] < 0,
            "meaning": PLANET_MEANINGS[name],
        })
    if not time_known:
        return positions, None
    system_code, system_name = b"P", "Placidus"
    try:
        cusps, angles = swe.houses(julian, latitude, longitude, system_code)
    except swe.Error:
        system_code, system_name = b"W", "Whole Sign"
        cusps, angles = swe.houses(julian, latitude, longitude, system_code)
    obliquity = swe.calc_ut(julian, swe.ECL_NUT)[0][0]
    for item in positions:
        planet_id = planet_ids[PLANETS.index(item["name"])]
        values, _ = swe.calc_ut(julian, planet_id, swe.FLG_SWIEPH | swe.FLG_SPEED)
        item["house"] = max(1, min(12, int(swe.house_pos(angles[2], latitude, obliquity, (values[0], values[1]), system_code))))
        item["houseMeaning"] = HOUSE_MEANINGS[item["house"]]
    return positions, {"ascendant": round(angles[0], 4), "mc": round(angles[1], 4), "system": system_name, "cusps": [round(value, 4) for value in cusps]}


def build_interpretation(positions: list[dict], path: int, sign: str, matrix: dict[str, int], aspects: list[dict]) -> dict:
    by_name = {item["name"]: item for item in positions}
    sun, moon = by_name["Солнце"], by_name["Луна"]
    venus, mars = by_name["Венера"], by_name["Марс"]
    dominant = sorted(matrix.items(), key=lambda pair: pair[1], reverse=True)[0]
    sections = [
        {
            "title": "Главная тема",
            "text": f"Ваш базовый стиль — действовать {SIGN_STYLES[sign]}. Число жизненного пути {path} добавляет задачу развивать этот стиль через опыт, а не через ожидание идеальных условий. Важный ориентир: выбирать не самый быстрый вариант, а тот, который можно поддерживать регулярно.",
        },
        {
            "title": "Личность и самореализация",
            "text": f"Солнце в {sun['sign']} в {sun['house']}-м доме показывает, что самоощущение раскрывается в теме «{HOUSE_MEANINGS[sun['house']].lower()}». Вы проявляетесь {SIGN_STYLES[sun['sign']]}. Сильная сторона — видеть, как превратить личное качество в заметный результат. Риск — оценивать себя только по внешнему признанию или продуктивности.",
        },
        {
            "title": "Эмоции и внутренняя опора",
            "text": f"Луна в {moon['sign']} в {moon['house']}-м доме описывает эмоциональную реакцию {SIGN_STYLES[moon['sign']]}. Безопасность для вас связана с темой «{HOUSE_MEANINGS[moon['house']].lower()}». В перегрузе полезно сначала назвать своё состояние и вернуть базовый ритм, а уже потом принимать важные решения.",
        },
        {
            "title": "Мышление и общение",
            "text": f"Меркурий в {by_name['Меркурий']['sign']} в {by_name['Меркурий']['house']}-м доме даёт способ думать и говорить {SIGN_STYLES[by_name['Меркурий']['sign']]}. Лучше всего вы объясняете сложное, когда связываете идею с конкретным примером. Важная практика — фиксировать договорённости письменно и не перегружать собеседника несколькими задачами сразу.",
        },
        {
            "title": "Любовь и близость",
            "text": f"Венера в {venus['sign']} в {venus['house']}-м доме показывает, что симпатия выражается {SIGN_STYLES[venus['sign']]}, а ценность отношений раскрывается в теме «{HOUSE_MEANINGS[venus['house']].lower()}». Вам подходят отношения, где есть одновременно уважение к границам и понятные проявления заботы. Не подменяйте гармонию замалчиванием неудобных вопросов.",
        },
        {
            "title": "Действие, деньги и карьера",
            "text": f"Марс в {mars['sign']} в {mars['house']}-м доме показывает, как вы добиваетесь целей: {SIGN_STYLES[mars['sign']]}. Энергию легче направить в проекты, связанные с темой «{HOUSE_MEANINGS[mars['house']].lower()}». Для финансовых и рабочих решений используйте проверяемые данные, сроки и лимиты; карта не заменяет профессиональную консультацию.",
        },
        {
            "title": "Ресурс и зона внимания",
            "text": f"В психоматрице сильнее всего представлена цифра {dominant[0]} ({dominant[1]} повторения): {NUMBER_MEANINGS[dominant[0]]['text']} Если какой-то цифры нет, это не «приговор», а навык, который полезно развивать намеренно через маленькие повторяемые действия.",
        },
    ]
    aspect_sections = [
        {"title": f"{item['first']} — {item['second']}: {item['type']}", "text": ASPECT_MEANINGS.get(item["type"], "Связь двух тем карты требует осознанного баланса.")}
        for item in aspects
    ]
    actions = [
        "Выберите одну цель на ближайшие 7 дней и заранее определите минимальный ежедневный шаг.",
        f"Важные разговоры проводите с учётом своей эмоциональной реакции Луны в {moon['sign']}: сначала пауза, затем формулировка просьбы.",
        "Раз в неделю сверяйте решения с тремя критериями: польза, цена и соответствие вашим ценностям.",
    ]
    return {"sections": sections, "aspects": aspect_sections, "actions": actions}


def calculate(payload: dict) -> dict:
    parsed = date.fromisoformat(payload["birthDate"])
    place = payload.get("placeName", "Не указан").strip() or "Не указан"
    time_known = bool(payload.get("birthTime"))
    latitude, geo_longitude, zone_name = birth_location(payload, time_known)
    moment_utc = birth_utc(payload, zone_name)
    positions, swiss_houses = swiss_positions(moment_utc, latitude, geo_longitude, time_known)
    sign = positions[0]["sign"]
    aspects = calculate_aspects(positions) if time_known else []
    path = life_path(payload["birthDate"])
    matrix = matrix_for(payload["birthDate"])
    if not time_known:
        detailed = {"sections": [{"title": "Карта без времени рождения", "text": "Планеты показаны на 12:00 UTC выбранной даты. Луна, дома, Асцендент и аспекты требуют точного времени рождения; знак Солнца возле границы знаков может измениться в течение суток."}], "aspects": [], "actions": ["Уточните время рождения, если хотите открыть дома и Асцендент."]}
    else:
        detailed = build_interpretation(positions, path, sign, matrix, aspects)
    return {
        "birthDate": payload["birthDate"], "birthTime": payload.get("birthTime") or "не указано",
        "place": place, "zodiac": sign, "lifePath": path,
        "personalArcana": personal_arcana(payload["birthDate"]),
        "soulNumber": reduce_number(sum(int(char) for char in payload["birthDate"].replace("-", ""))),
        "nameNumber": name_number(payload.get("fullName", "")) if payload.get("fullName") else None,
        "matrix": matrix, "planets": positions, "aspects": aspects,
        "numberMeanings": NUMBER_MEANINGS,
        "houseMeanings": HOUSE_MEANINGS,
        "houses": swiss_houses if time_known else None,
        "timeKnown": time_known,
        "coordinates": {"latitude": latitude, "longitude": geo_longitude} if time_known else None,
        "birthTimezone": zone_name,
        "birthUtc": moment_utc.isoformat(timespec="minutes") if time_known else None,
        "interpretation": detailed["sections"][0]["text"],
        "interpretationSections": detailed["sections"],
        "interpretationAspects": detailed["aspects"],
        "practicalActions": detailed["actions"],
        "disclaimer": DISCLAIMER,
        "calculationMode": "swiss-ephemeris",
    }


def forecast(chart: dict, period: str) -> dict:
    key = f"{chart['birthDate']}:{period}:{date.today().isoformat()}"
    luck = int(hashlib.sha256(key.encode()).hexdigest()[:2], 16) % 10 + 1
    texts = {
        "day": "День подходит для спокойного завершения начатого и честного разговора с собой.",
        "week": "Неделя раскрывается через последовательные шаги: не торопите события и фиксируйте приоритеты.",
        "month": "Месяц предлагает укрепить личные границы, пересмотреть ресурсы и оставить место для вдохновения.",
    }
    return {
        "period": period,
        "luck": luck,
        "text": texts.get(period, texts["day"]),
        "areas": {
            "Любовь": "Говорите о чувствах прямо и оставляйте место для взаимности.",
            "Деньги": "Проверьте приоритеты и избегайте решений на эмоциях.",
            "Карьера": "Полезно завершить один важный шаг, а не распыляться.",
            "Здоровье": "Поддержите базовый режим сна, отдыха и спокойного движения.",
        },
        "disclaimer": DISCLAIMER,
    }


def compatibility(first: dict, second: dict) -> dict:
    score = 50 + (life_path(first["birthDate"]) * 7 + life_path(second["birthDate"]) * 3) % 46
    return {"score": score, "summary": "Связь раскрывается через уважение к разным темпам и открытый диалог.", "disclaimer": DISCLAIMER}


def make_interpretation(chart: dict, kind: str) -> str:
    cache_key = hashlib.sha256(json.dumps([chart, kind], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    module = "astrology" if kind in ("chart", "astrology", "natal") else "numerology"
    user_prompt = (
        json.dumps({"type": module, "data": chart}, ensure_ascii=False)
        + "\nСоставь связный персональный ответ по правилам выбранного модуля."
    )
    system_prompt = NUMEROLOGY_SYSTEM_PROMPT if module == "numerology" else AI_SYSTEM_PROMPT
    return cache_ai_text(cache_key, system_prompt, user_prompt)[0]


def tarot_ai_interpretation(spread: dict) -> tuple[str, bool]:
    cache_key = hashlib.sha256(json.dumps(spread, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    user_prompt = (
        json.dumps({"type": "tarot", "data": {
            "question": spread["question"],
            "spread": spread["spread"],
            "cards": spread["cards"],
            "personalArcana": spread.get("personalArcana"),
        }}, ensure_ascii=False)
        + "\nДай содержательную интерпретацию по правилам модуля TAROT."
    )
    try:
        return cache_ai_text(cache_key, AI_SYSTEM_PROMPT, user_prompt)
    except (ValueError, OSError):
        return "\n\n".join(card["interpretation"] for card in spread["cards"]) + "\n\n" + spread["summary"], False


def ai_forecast(chart: dict, period: str, user_name: str = "") -> dict:
    base = forecast(chart, period)
    compact_chart = {
        "birthDate": chart.get("birthDate"),
        "birthTime": chart.get("birthTime"),
        "place": chart.get("place"),
        "zodiac": chart.get("zodiac"),
        "lifePath": chart.get("lifePath"),
        "soulNumber": chart.get("soulNumber"),
        "nameNumber": chart.get("nameNumber"),
        "matrix": chart.get("matrix"),
        "personalArcana": chart.get("personalArcana"),
        "planets": [
            {
                "name": planet.get("name"),
                "sign": planet.get("sign"),
                "house": planet.get("house"),
                "retrograde": planet.get("retrograde"),
            }
            for planet in chart.get("planets", [])
        ],
        "aspects": chart.get("aspects", []),
    }
    cache_key = hashlib.sha256(json.dumps([compact_chart, period, user_name, date.today().isoformat()], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    user_prompt = json.dumps({
        "type": "daily",
        "data": {"name": user_name, "period": period, "date": date.today().isoformat(), "chart": compact_chart, "baseTransitContext": base},
    }, ensure_ascii=False) + "\nСформулируй прогноз строго по правилам ежедневного модуля."
    text = cache_ai_text(cache_key, DAILY_SYSTEM_PROMPT, user_prompt, max_tokens=1200)[0]
    return {**base, "text": text, "areas": {}, "aiProvider": "YandexGPT"}


class Handler(BaseHTTPRequestHandler):
    def send_json(self, status: int, payload: dict, headers: dict[str, str] | None = None) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, file_path: Path) -> None:
        body = file_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(file_path.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def payload(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        return json.loads(self.rfile.read(length))

    def do_GET(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        if path == "/api/health":
            self.send_json(200, {"status": "ok", "service": "astro-app", "mode": "local"})
        elif path == "/api/config":
            yandex_ready = bool((os.getenv("YANDEX_API_KEY") or os.getenv("YANDEXGPT_API_KEY")) and os.getenv("YANDEX_FOLDER_ID"))
            self.send_json(200, {"telegram": bool(os.getenv("BOT_TOKEN")), "ai": yandex_ready, "aiProvider": "YandexGPT" if yandex_ready else None, "stars": bool(os.getenv("BOT_TOKEN"))})
        elif path == "/api/destiny-matrix":
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            birth_date = query.get("birthDate", [""])[0]
            try:
                self.send_json(200, destiny_matrix.calculate(birth_date))
            except ValueError:
                self.send_json(400, {"error": "Укажите корректную дату рождения в формате ГГГГ-ММ-ДД."})
        elif path == "/api/lunar":
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            requested = query.get("date", [date.today().isoformat()])[0]
            lunar = lunar_calendar_day(date.fromisoformat(requested))
            lunar["reflection"] = LUNAR_REFLECTIONS[LUNAR_PHASES.index(lunar["phase"])]
            lunar["dayPrompt"] = LUNAR_DAY_PROMPTS[(lunar["lunarDay"] or 1) - 1]
            self.send_json(200, lunar)
        elif path == "/api/sky-overview":
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            birth = query.get("birthDate", [""])[0]
            start = date.fromisoformat(query.get("start", [date.today().isoformat()])[0])
            self.send_json(200, sky_overview(date.fromisoformat(birth) if birth else None, start))
        elif path == "/api/elements":
            user = validate_telegram_init_data(self.headers.get("X-Telegram-Init-Data", ""))
            chart = read_data().get("users", {}).get(str(user["id"]), {}).get("chart", {})
            self.send_json(200, element_balance(chart))
        elif path == "/api/journal":
            user = validate_telegram_init_data(self.headers.get("X-Telegram-Init-Data", ""))
            entries = read_data().get("users", {}).get(str(user["id"]), {}).get("journal", [])
            self.send_json(200, {"entries": entries})
        elif path == "/api/events":
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            first = date.fromisoformat(query.get("start", [date.today().isoformat()])[0])
            self.send_json(200, {"days": [event_guidance(first + timedelta(days=index)) for index in range(31)]})
        elif path == "/api/forecast-history":
            member = validate_telegram_init_data(self.headers.get("X-Telegram-Init-Data", ""))
            records = read_data().get("users", {}).get(str(member["id"]), {}).get("forecastHistory", [])
            self.send_json(200, {"history": records})
        elif path == "/api/preferences":
            member = validate_telegram_init_data(self.headers.get("X-Telegram-Init-Data", ""))
            prefs = read_data().get("users", {}).get(str(member["id"]), {}).get("preferences", {})
            self.send_json(200, {"topics": prefs.get("topics", ["общий"]), "hour": prefs.get("hour", 9), "frequency": prefs.get("frequency", "off"), "timezone": prefs.get("timezone", "Europe/Moscow")})
        elif path == "/api/invitations":
            member = validate_telegram_init_data(self.headers.get("X-Telegram-Init-Data", ""))
            data = read_data()
            invitations = []
            for token, record in data.get("invitations", {}).items():
                recipient_id = record.get("recipientId") or record.get("acceptedBy")
                is_owner = record["ownerId"] == str(member["id"])
                if not is_owner and recipient_id != str(member["id"]):
                    continue
                other_id = recipient_id if is_owner else record["ownerId"]
                other = data.get("users", {}).get(str(other_id), {})
                other_name = other.get("firstName") or ("@" + other["username"] if other.get("username") else "Пользователь Telegram") if other_id else "Ссылка ещё не открыта"
                invitations.append(dict(token=token, status=record["status"], result=record.get("result"), createdAt=record.get("createdAt"), acceptedAt=record.get("acceptedAt"), direction="outgoing" if is_owner else "incoming", otherName=other_name))
            invitations.sort(key=lambda item: item.get("createdAt") or "", reverse=True)
            self.send_json(200, {"invitations": invitations})
        elif path == "/api/access":
            telegram_user = validate_telegram_init_data(self.headers.get("X-Telegram-Init-Data", ""))
            admin = is_admin_telegram_user(telegram_user)
            user = register_user(telegram_user, "mini_app")
            subscription = admin_subscription() if admin else user.get("subscription")
            self.send_json(200, {"isAdmin": admin, "subscription": subscription if is_active_subscription(subscription) else None})
        elif path == "/api/tarot/topics":
            self.send_json(200, {"topics": TAROT_TOPICS, "spreads": TAROT_SPREADS, "decks": ["classic", "midnight", "gold"], "disclaimer": TAROT_DISCLAIMER})
        elif path.startswith("/api/tarot/history"):
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            user_id = query.get("userId", ["local"])[0]
            data = read_data()
            self.send_json(200, {"history": data["users"].get(str(user_id), {}).get("tarotHistory", [])})
        elif path.startswith("/api/tarot/card-of-day"):
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            user_id = query.get("userId", ["local"])[0]
            deck = tarot_deck()
            card = deck[int(hashlib.sha256(f"{user_id}:{date.today().isoformat()}".encode()).hexdigest(), 16) % len(deck)]
            self.send_json(200, {"date": date.today().isoformat(), "card": card, "message": "Карта дня — повод для осознанного вопроса, а не готовый прогноз.", "disclaimer": TAROT_DISCLAIMER})
        elif path.startswith("/api/tarot/arcana"):
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            birth_date = query.get("birthDate", [""])[0]
            if not birth_date:
                raise ValueError("birthDate is required")
            self.send_json(200, {"birthDate": birth_date, "personalArcana": personal_arcana(birth_date)})
        elif path.startswith("/api/forecast/"):
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            requested_user_id = query.get("userId", ["local"])[0]
            user_id = requested_user_id
            init_data = self.headers.get("X-Telegram-Init-Data", "")
            try:
                telegram_user = validate_telegram_init_data(init_data) if init_data else {}
            except ValueError as error:
                self.send_json(400, {"error": str(error)})
                return
            if telegram_user:
                user_id = str(telegram_user["id"])
            data = read_data()
            user = data.get("users", {}).get(str(user_id), {})
            legacy_user = data.get("users", {}).get(str(requested_user_id), {})
            if telegram_user and not user.get("chart") and legacy_user.get("chart"):
                user = data["users"].setdefault(str(user_id), {})
                user["chart"] = legacy_user["chart"]
                user.setdefault("firstName", legacy_user.get("firstName", ""))
                write_data(data)
            chart = user.get("chart")
            if not chart:
                self.send_json(400, {"error": "Сначала постройте натальную карту"})
                return
            if telegram_user and not (is_admin_telegram_user(telegram_user) or is_active_subscription(user.get("subscription"))):
                self.send_json(402, {"error": "Для персонального прогноза нужна подписка"})
                return
            try:
                result = ai_forecast(chart, path.rsplit("/", 1)[-1], user.get("firstName", ""))
            except ValueError as error:
                self.send_json(502, {"error": str(error)})
                return
            if telegram_user:
                record_id = hashlib.sha256(f"{user_id}:{path}:{date.today().isoformat()}".encode()).hexdigest()[:16]
                history = user.setdefault("forecastHistory", [])
                if not any(item["id"] == record_id for item in history):
                    history.append({"id": record_id, "date": date.today().isoformat(), "period": path.rsplit("/", 1)[-1], "text": result.get("text", ""), "useful": None})
                    user["forecastHistory"] = history[-90:]
                    write_data(data)
            self.send_json(200, result)
        elif path == "/admin/session":
            try:
                admin = require_admin(self)
                self.send_json(200, {"authenticated": True, "adminId": str(admin["id"])})
            except (PermissionError, ValueError):
                self.send_json(200, {"authenticated": False, "passwordConfigured": bool(os.getenv("ADMIN_PASSWORD"))})
        elif path == "/admin/stats":
            try:
                admin = require_admin(self)
            except PermissionError as error:
                self.send_json(403, {"error": str(error)})
                return
            except ValueError as error:
                self.send_json(503, {"error": str(error)})
                return
            data = read_data()
            users = list(data.get("users", {}).values())
            cutoff = datetime.utcnow() - timedelta(days=7)
            registrations = {}
            for user in users:
                day = (user.get("registeredAt") or "")[:10]
                if day:
                    registrations[day] = registrations.get(day, 0) + 1
            vip = []
            for user in users:
                subscription = user.get("subscription") or {}
                if is_active_subscription(subscription):
                    vip.append(user)
            messages = data.get("feedback_messages", [])
            invitations = list(data.get("invitations", {}).values())
            self.send_json(200, {"totalUsers": len(users), "activeUsers": sum(user_is_active(u, cutoff) for u in users), "vipUsers": len(vip), "withChart": sum(bool(u.get("chart")) for u in users), "newMessages": sum(m.get("status", "new") == "new" for m in messages), "totalMessages": len(messages), "pendingInvitations": sum(i.get("status") == "pending" for i in invitations), "registrations": [{"date": day, "count": count} for day, count in sorted(registrations.items())], "adminId": str(admin["id"])})
        elif path == "/admin/users":
            try:
                require_admin(self)
            except PermissionError as error:
                self.send_json(403, {"error": str(error)})
                return
            except ValueError as error:
                self.send_json(503, {"error": str(error)})
                return
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            search = query.get("search", [""])[0].casefold()
            vip_filter = query.get("vip", [""])[0]
            active_filter = query.get("active", [""])[0]
            data = read_data()
            users = []
            cutoff = datetime.utcnow() - timedelta(days=7)
            for user_id, user in data.get("users", {}).items():
                if search and search not in f"{user_id} {user.get('username', '')} {user.get('firstName', '')}".casefold():
                    continue
                subscription = user.get("subscription") or {}
                is_vip = is_active_subscription(subscription)
                is_active = user_is_active(user, cutoff)
                if vip_filter in ("true", "false") and is_vip != (vip_filter == "true"):
                    continue
                if active_filter in ("true", "false") and is_active != (active_filter == "true"):
                    continue
                users.append({"userId": str(user_id), "telegramId": user.get("telegramId", str(user_id)), "username": user.get("username", ""), "firstName": user.get("firstName", ""), "lastName": user.get("lastName", ""), "languageCode": user.get("languageCode", ""), "registeredAt": user.get("registeredAt"), "lastActiveAt": user.get("lastActiveAt"), "lastSource": user.get("lastSource", ""), "sources": user.get("sources", []), "subscription": user.get("subscription"), "isVip": is_vip, "isActive": is_active})
            sort_key = query.get("sort", ["registeredAt"])[0]
            users.sort(key=lambda item: item.get(sort_key) or "", reverse=query.get("direction", ["desc"])[0] != "asc")
            self.send_json(200, {"users": users})
        elif path == "/admin/feedback":
            try:
                require_admin(self)
            except PermissionError as error:
                self.send_json(403, {"error": str(error)})
                return
            except ValueError as error:
                self.send_json(503, {"error": str(error)})
                return
            data = read_data()
            messages = data.get("feedback_messages", [])
            users = data.get("users", {})
            self.send_json(200, {"messages": [{**item, "firstName": users.get(str(item.get("userId")), {}).get("firstName", "")} for item in messages]})
        elif path == "/admin/actions":
            try:
                require_admin(self)
            except PermissionError as error:
                self.send_json(403, {"error": str(error)})
                return
            except ValueError as error:
                self.send_json(503, {"error": str(error)})
                return
            self.send_json(200, {"actions": read_data().get("admin_actions", [])[-100:][::-1]})
        elif path == "/admin/admins":
            try:
                admin = require_admin(self)
            except PermissionError as error:
                self.send_json(403, {"error": str(error)})
                return
            except ValueError as error:
                self.send_json(503, {"error": str(error)})
                return
            data = read_data()
            env_ids = {
                value.strip() for value in (
                    os.getenv("ADMIN_TELEGRAM_ID", "") + "," + os.getenv("ADMIN_TELEGRAM_IDS", "")
                ).split(",") if value.strip()
            }
            stored = [{"telegramId": str(key), "source": "database"} for key in data.get("admins", {})]
            self.send_json(200, {"admins": [{"telegramId": value, "source": "environment", "protected": value == os.getenv("ADMIN_TELEGRAM_ID")} for value in sorted(env_ids)] + stored, "requestedBy": str(admin["id"])})
        elif path in ("/admin", "/admin/"):
            self.send_file(STATIC / "admin.html")
        else:
            relative = "index.html" if path == "/" else urllib.parse.unquote(path.removeprefix("/"))
            file_path = (STATIC / relative).resolve()
            if file_path.is_file() and STATIC.resolve() in file_path.parents:
                self.send_file(file_path)
            else:
                self.send_error(404, "Not found")

    def do_POST(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        try:
            payload = self.payload()
            if path == "/admin/login":
                if not admin_origin_valid(self):
                    raise PermissionError("Invalid request origin")
                configured = os.getenv("ADMIN_PASSWORD", "")
                if not configured or not admin_session_secret():
                    self.send_json(503, {"error": "Вход по паролю ещё не настроен"})
                    return
                address = self.client_address[0]
                now = datetime.now(timezone.utc).timestamp()
                with ADMIN_LOGIN_LOCK:
                    count, blocked_until = ADMIN_LOGIN_ATTEMPTS.get(address, (0, 0))
                    if blocked_until > now:
                        self.send_json(429, {"error": "Слишком много попыток. Попробуйте через 15 минут"})
                        return
                    supplied = str(payload.get("password", ""))[:256]
                    if not hmac.compare_digest(supplied, configured):
                        count += 1
                        ADMIN_LOGIN_ATTEMPTS[address] = (0, now + 900) if count >= 5 else (count, 0)
                        self.send_json(401, {"error": "Неверный пароль"})
                        return
                    ADMIN_LOGIN_ATTEMPTS.pop(address, None)
                self.send_json(200, {"ok": True}, {"Set-Cookie": admin_session_cookie()})
            elif path == "/admin/logout":
                self.send_json(200, {"ok": True}, {"Set-Cookie": "astro_admin=; HttpOnly; Secure; SameSite=Strict; Path=/admin; Max-Age=0"})
            elif path == "/api/ask-chart":
                member = validate_telegram_init_data(self.headers.get("X-Telegram-Init-Data", ""))
                chart = read_data().get("users", {}).get(str(member["id"]), {}).get("chart")
                if not chart: raise ValueError("Сначала постройте натальную карту")
                self.send_json(200, {"answer": ask_natal_chart(chart, str(payload.get("question", ""))), "disclaimer": DISCLAIMER})
            elif path == "/api/forecast-feedback":
                member = validate_telegram_init_data(self.headers.get("X-Telegram-Init-Data", ""))
                data = read_data()
                history = data.get("users", {}).get(str(member["id"]), {}).get("forecastHistory", [])
                record = next((item for item in history if item["id"] == str(payload.get("id", ""))), None)
                if record is None or type(payload.get("useful")) is not bool: raise ValueError("Прогноз или оценка не найдены")
                record["useful"] = payload["useful"]
                write_data(data)
                self.send_json(200, {"ok": True})
            elif path == "/api/preferences":
                member = validate_telegram_init_data(self.headers.get("X-Telegram-Init-Data", ""))
                topics = payload.get("topics", [])
                hour = payload.get("hour", 9)
                frequency = payload.get("frequency", "daily")
                timezone_name = str(payload.get("timezone", "Europe/Moscow"))
                from zoneinfo import ZoneInfo
                if not isinstance(topics, list) or not set(topics) <= {"общий", "отношения", "работа", "самочувствие"} or not isinstance(hour, int) or not 0 <= hour <= 23 or frequency not in ("daily", "weekly", "off"):
                    raise ValueError("Некорректные настройки уведомлений")
                ZoneInfo(timezone_name)
                preferences = {"topics": topics or ["общий"], "hour": hour, "frequency": frequency, "timezone": timezone_name}
                data = read_data()
                data["users"].setdefault(str(member["id"]), {})["preferences"] = preferences
                write_data(data)
                self.send_json(200, preferences)
            elif path == "/api/invitations":
                member = validate_telegram_init_data(self.headers.get("X-Telegram-Init-Data", ""))
                data = read_data()
                owner = data.get("users", {}).get(str(member["id"]), {})
                if not owner.get("chart", {}).get("birthDate"): raise ValueError("Сначала постройте свою карту")
                token = secrets.token_urlsafe(18)
                data.setdefault("invitations", {})[token] = {"ownerId": str(member["id"]), "createdAt": datetime.now(timezone.utc).isoformat(), "status": "pending"}
                write_data(data)
                self.send_json(200, {"token": token})
            elif path == "/api/invitations/open":
                bot_token = os.getenv("BOT_TOKEN", "")
                if bot_token and hmac.compare_digest(self.headers.get("X-Bot-Token", ""), bot_token):
                    member = {"id": str(payload.get("userId", ""))}
                    if not member["id"].isdigit(): raise ValueError("Некорректный пользователь")
                else:
                    member = validate_telegram_init_data(self.headers.get("X-Telegram-Init-Data", ""))
                token = str(payload.get("token", ""))
                data = read_data()
                invite = data.get("invitations", {}).get(token)
                if not invite or invite["ownerId"] == str(member["id"]): raise ValueError("Приглашение недоступно")
                recipient_id = invite.get("recipientId") or invite.get("acceptedBy")
                if recipient_id and recipient_id != str(member["id"]): raise ValueError("Приглашение адресовано другому человеку")
                if invite["status"] == "pending" and datetime.fromisoformat(invite["createdAt"]) < datetime.now(timezone.utc) - timedelta(days=7): raise ValueError("Срок приглашения истёк")
                if not recipient_id:
                    invite["recipientId"] = str(member["id"])
                    invite["openedAt"] = datetime.now(timezone.utc).isoformat()
                    write_data(data)
                sender = data.get("users", {}).get(invite["ownerId"], {})
                sender_name = sender.get("firstName") or ("@" + sender["username"] if sender.get("username") else "Пользователь Telegram")
                self.send_json(200, {"status": invite["status"], "senderName": sender_name, "result": invite.get("result")})
            elif path == "/api/invitations/accept":
                member = validate_telegram_init_data(self.headers.get("X-Telegram-Init-Data", ""))
                if payload.get("consent") is not True: raise ValueError("Необходимо согласие второго человека")
                second_date = date.fromisoformat(str(payload.get("birthDate", "")))
                token = str(payload.get("token", ""))
                data = read_data()
                invite = data.get("invitations", {}).get(token)
                if invite and invite.get("status") == "accepted" and invite.get("acceptedBy") == str(member["id"]):
                    self.send_json(200, invite["result"])
                    return
                if not invite or invite["status"] != "pending" or invite["ownerId"] == str(member["id"]): raise ValueError("Приглашение недоступно")
                if invite.get("recipientId") and invite["recipientId"] != str(member["id"]): raise ValueError("Приглашение адресовано другому человеку")
                if datetime.fromisoformat(invite["createdAt"]) < datetime.now(timezone.utc) - timedelta(days=7): raise ValueError("Срок приглашения истёк")
                first = data.get("users", {}).get(invite["ownerId"], {}).get("chart", {})
                if not first.get("birthDate"): raise ValueError("Карта пригласившего недоступна")
                invite["result"] = compatibility({"birthDate": first["birthDate"]}, {"birthDate": second_date.isoformat()})
                invite["status"] = "accepted"
                invite["acceptedBy"] = str(member["id"])
                invite["recipientId"] = str(member["id"])
                invite["acceptedAt"] = datetime.now(timezone.utc).isoformat()
                write_data(data)
                self.send_json(200, invite["result"])
            elif path == "/api/invitations/decline":
                member = validate_telegram_init_data(self.headers.get("X-Telegram-Init-Data", ""))
                data = read_data()
                invite = data.get("invitations", {}).get(str(payload.get("token", "")))
                if not invite or invite["ownerId"] == str(member["id"]): raise ValueError("Приглашение недоступно")
                if invite.get("recipientId") and invite["recipientId"] != str(member["id"]): raise ValueError("Приглашение адресовано другому человеку")
                if invite["status"] not in ("pending", "declined"): raise ValueError("Приглашение уже принято")
                invite["recipientId"] = str(member["id"])
                invite["status"] = "declined"
                invite.setdefault("declinedAt", datetime.now(timezone.utc).isoformat())
                write_data(data)
                self.send_json(200, {"status": "declined"})
            elif path == "/api/journal":
                user = validate_telegram_init_data(self.headers.get("X-Telegram-Init-Data", ""))
                mood = str(payload.get("mood", "")).strip()[:40]
                dream = str(payload.get("dream", "")).strip()[:2000]
                reflection = str(payload.get("reflection", "")).strip()[:2000]
                if not any((mood, dream, reflection)):
                    raise ValueError("Добавьте запись или отметьте настроение")
                data = read_data()
                profile = data["users"].setdefault(str(user["id"]), {})
                entry = {"date": date.today().isoformat(), "mood": mood, "dream": dream, "reflection": reflection, "moon": lunar_calendar_day(date.today())["phase"]}
                profile.setdefault("journal", []).append(entry)
                profile["journal"] = profile["journal"][-365:]
                write_data(data)
                self.send_json(200, entry)
            elif path == "/api/forecast/day":
                init_data = self.headers.get("X-Telegram-Init-Data", "")
                member = validate_telegram_init_data(init_data) if init_data else None
                data = read_data() if member else None
                user = data.get("users", {}).get(str(member["id"]), {}) if member else {}
                chart = user.get("chart") if member else payload.get("chart")
                if not isinstance(chart, dict) or not chart.get("birthDate"):
                    raise ValueError("Сначала постройте натальную карту")
                if member and not (is_admin_telegram_user(member) or is_active_subscription(user.get("subscription"))):
                    self.send_json(402, {"error": "Для персонального прогноза нужна подписка"})
                    return
                result = ai_forecast(chart, "day", str(user.get("firstName", "") if member else payload.get("firstName", "")))
                if member:
                    record_id = hashlib.sha256(f"{member['id']}:day:{date.today().isoformat()}".encode()).hexdigest()[:16]
                    history = user.setdefault("forecastHistory", [])
                    if not any(item["id"] == record_id for item in history):
                        history.append({"id": record_id, "date": date.today().isoformat(), "period": "day", "text": result.get("text", ""), "useful": None})
                        user["forecastHistory"] = history[-90:]
                        write_data(data)
                self.send_json(200, result)
            elif path == "/api/calculate":
                if not payload.get("birthDate"):
                    raise ValueError("birthDate is required")
                init_data = self.headers.get("X-Telegram-Init-Data", "")
                telegram_user = validate_telegram_init_data(init_data) if init_data else {}
                if telegram_user:
                    register_user(telegram_user, "mini_app")
                    payload["telegramUser"] = telegram_user
                    payload["userId"] = str(telegram_user["id"])
                chart = calculate(payload)
                user_id = payload.get("userId", "local")
                data = read_data()
                user = data["users"].setdefault(user_id, {"freeAttemptUsed": False, "subscription": None, "telegramId": user_id})
                user.setdefault("registeredAt", datetime.utcnow().isoformat())
                user["lastActiveAt"] = datetime.utcnow().isoformat()
                if telegram_user:
                    user["telegramId"] = telegram_user["id"]
                    user["firstName"] = telegram_user.get("first_name", "")
                    user["username"] = telegram_user.get("username", "")
                if is_admin_telegram_user(telegram_user):
                    user["subscription"] = admin_subscription()
                    chart["adminAccess"] = True
                    chart["subscription"] = user["subscription"]
                if user["freeAttemptUsed"] and not is_active_subscription(user.get("subscription")):
                    chart["locked"] = True
                user["freeAttemptUsed"] = True
                user["chart"] = chart
                chart["userId"] = str(user_id)
                write_data(data)
                self.send_json(200, chart)
            elif path == "/api/register-user":
                expected = os.getenv("BOT_TOKEN", "")
                if not expected or self.headers.get("X-Bot-Token", "") != expected:
                    raise PermissionError("Bot registration access denied")
                telegram_user = payload.get("telegramUser") or payload
                user = register_user(telegram_user, "bot")
                self.send_json(200, {"ok": True, "userId": user["telegramId"]})
            elif path == "/api/feedback":
                init_data = self.headers.get("X-Telegram-Init-Data", "")
                sender = validate_telegram_init_data(init_data)
                message = str(payload.get("message", "")).strip()
                if not message or len(message) > 2000:
                    raise ValueError("Feedback message must contain 1-2000 characters")
                data = read_data()
                sender_id = str(sender["id"])
                data.setdefault("feedback_messages", []).append({
                    "id": hashlib.sha256(f"{sender_id}:{datetime.utcnow().isoformat()}".encode()).hexdigest()[:16],
                    "userId": sender_id, "username": sender.get("username", ""),
                    "message": message, "status": "new", "createdAt": datetime.utcnow().isoformat(),
                })
                write_data(data)
                admin_id = os.getenv("ADMIN_TELEGRAM_ID")
                if admin_id:
                    try:
                        telegram_api("sendMessage", {"chat_id": admin_id, "text": f"Новое сообщение от пользователя {sender_id} (@{sender.get('username', 'без username')}):\n\n{message}"})
                    except (OSError, ValueError):
                        pass
                self.send_json(200, {"ok": True})
            elif path == "/api/bot-feedback":
                expected = os.getenv("BOT_TOKEN", "")
                if not expected or not hmac.compare_digest(self.headers.get("X-Bot-Token", ""), expected):
                    raise PermissionError("Bot access denied")
                sender_id = str(payload.get("userId", ""))
                message = str(payload.get("message", "")).strip()
                if not sender_id.isdigit() or not message or len(message) > 2000:
                    raise ValueError("Invalid sender or message")
                data = read_data()
                sender = data.get("users", {}).get(sender_id, {})
                if not sender:
                    raise ValueError("User not found")
                data.setdefault("feedback_messages", []).append({
                    "id": hashlib.sha256(f"{sender_id}:{datetime.now(timezone.utc).isoformat()}".encode()).hexdigest()[:16],
                    "userId": sender_id, "username": sender.get("username", ""),
                    "message": message, "status": "new", "source": "bot", "createdAt": datetime.now(timezone.utc).isoformat(),
                })
                write_data(data)
                admin_id = os.getenv("ADMIN_TELEGRAM_ID")
                if admin_id and admin_id != sender_id:
                    try:
                        telegram_api("sendMessage", {"chat_id": admin_id, "text": f"Новое сообщение от пользователя {sender_id} (@{sender.get('username', 'без username')}):\n\n{message}"})
                    except (OSError, ValueError):
                        pass
                self.send_json(200, {"ok": True})
            elif path == "/api/interpretation":
                self.send_json(200, {"text": make_interpretation(payload["chart"], payload.get("kind", "day")), "cached": True})
            elif path == "/api/tarot/spread":
                user_id = str(payload.get("userId", "local"))
                init_data = self.headers.get("X-Telegram-Init-Data", "")
                telegram_user = validate_telegram_init_data(init_data) if init_data else {}
                if telegram_user:
                    user_id = str(telegram_user["id"])
                data = read_data()
                user = data["users"].setdefault(user_id, {"freeAttemptUsed": False, "subscription": None})
                is_admin_user = bool(telegram_user and str(telegram_user["id"]) in admin_ids())
                if is_admin_user:
                    user["subscription"] = admin_subscription()
                today = date.today().isoformat()
                tarot_usage = user.setdefault("tarotUsage", {"date": today, "count": 0})
                if tarot_usage.get("date") != today:
                    tarot_usage = {"date": today, "count": 0}
                    user["tarotUsage"] = tarot_usage
                if tarot_usage["count"] >= 1 and not is_admin_user and not is_active_subscription(user.get("subscription")):
                    self.send_json(402, {"error": "daily_tarot_limit", "message": "Бесплатный расклад на сегодня уже использован.", "disclaimer": TAROT_DISCLAIMER})
                    return
                if user.get("chart", {}).get("birthDate"):
                    payload["birthDate"] = user["chart"]["birthDate"]
                spread = tarot_spread(payload)
                spread["aiInterpretation"], spread["aiCached"] = tarot_ai_interpretation(spread)
                tarot_usage["count"] += 1
                user.setdefault("tarotHistory", []).append({"createdAt": datetime.utcnow().isoformat(), "spread": spread})
                write_data(data)
                self.send_json(200, spread)
            elif path == "/api/compatibility":
                self.send_json(200, compatibility(payload["first"], payload["second"]))
            elif path == "/api/subscribe":
                if os.getenv("BOT_TOKEN") and self.headers.get("X-Bot-Token") != os.environ["BOT_TOKEN"]:
                    raise PermissionError("Подписка активируется только после подтверждения оплаты")
                user_id = str(payload.get("userId", "local"))
                charge_id = str(payload.get("telegramPaymentChargeId", ""))
                if os.getenv("BOT_TOKEN") and (not charge_id or payload.get("invoicePayload") != f"subscription:monthly:{user_id}"):
                    raise ValueError("Некорректное подтверждение платежа")
                data = read_data()
                if charge_id and charge_id in data.setdefault("paymentCharges", []):
                    self.send_json(200, data["users"].get(user_id, {}).get("subscription", {}))
                    return
                expires = datetime.utcnow() + timedelta(days=30)
                if payload.get("subscriptionExpirationDate"):
                    expires = datetime.fromtimestamp(int(payload["subscriptionExpirationDate"]), timezone.utc).replace(tzinfo=None)
                data["users"].setdefault(user_id, {})["subscription"] = {
                    "plan": payload.get("plan", "monthly"), "status": "active",
                    "expiresAt": expires.isoformat(),
                    "paymentMode": "telegram-stars" if charge_id else "demo-stars",
                }
                if charge_id:
                    data["paymentCharges"].append(charge_id)
                write_data(data)
                self.send_json(200, data["users"][user_id]["subscription"])
            elif path == "/api/invoice":
                if not os.getenv("BOT_TOKEN"):
                    raise ValueError("BOT_TOKEN is not configured")
                user_id = str(validate_telegram_init_data(self.headers.get("X-Telegram-Init-Data", ""))["id"])
                request_body = json.dumps({
                    "title": "Astro App · месяц",
                    "description": "Персональные прогнозы, совместимость и ежедневные подсказки.",
                    "payload": f"subscription:monthly:{user_id}",
                    "currency": "XTR",
                    "prices": [{"label": "Месячная подписка", "amount": int(os.getenv("MONTHLY_STARS", "300"))}],
                    "subscription_period": 2592000,
                }).encode()
                request = urllib.request.Request(
                    f"https://api.telegram.org/bot{os.environ['BOT_TOKEN']}/createInvoiceLink",
                    data=request_body, headers={"Content-Type": "application/json"},
                )
                with urllib.request.urlopen(request, timeout=10) as response:
                    invoice = json.loads(response.read())
                if not invoice.get("ok"):
                    raise ValueError("Telegram invoice creation failed")
                self.send_json(200, {"invoiceUrl": invoice["result"]})
            elif path == "/api/analytics":
                data = read_data()
                data["events"].append({"name": payload.get("name"), "at": datetime.utcnow().isoformat()})
                write_data(data)
                self.send_json(200, {"ok": True})
            elif path == "/api/geocode":
                self.send_json(200, {"results": geocode_city(str(payload.get("query", "")))})
            elif path == "/admin/set-vip":
                admin = require_admin(self)
                target = str(payload.get("userId", "")).strip()
                username = str(payload.get("username", "")).strip().lstrip("@").casefold()
                data = read_data()
                if not target and username:
                    target = next((user_id for user_id, user in data.get("users", {}).items() if user.get("username", "").casefold() == username), "")
                if not target or target not in data.get("users", {}):
                    raise ValueError("User not found")
                user = data["users"][target]
                enabled = bool(payload.get("vip", True))
                target_is_admin = target in admin_ids()
                if enabled:
                    days = max(1, min(int(payload.get("days", 30)), 3650))
                    user["subscription"] = admin_subscription() if target_is_admin else {"plan": "admin", "status": "active", "expiresAt": (datetime.utcnow() + timedelta(days=days)).isoformat(), "paymentMode": "admin"}
                    action = "vip_granted"
                    message = str(payload.get("message") or ("Вам активирован постоянный VIP-доступ администратора." if target_is_admin else f"Вам активирован VIP-доступ на {days} дней."))
                else:
                    if target_is_admin:
                        raise ValueError("VIP-доступ администратора нельзя отключить")
                    user["subscription"] = None
                    action = "vip_revoked"
                    message = str(payload.get("message") or "Ваш VIP-доступ отключён.")
                record_admin_action(data, str(admin["id"]), action, target, {"days": payload.get("days", 30)})
                write_data(data)
                if payload.get("notify", True) and user.get("telegramId"):
                    telegram_api("sendMessage", {"chat_id": user["telegramId"], "text": message})
                self.send_json(200, {"ok": True, "userId": target, "subscription": user.get("subscription")})
            elif path == "/admin/feedback":
                admin = require_admin(self)
                target = str(payload.get("userId", "")).strip()
                message = str(payload.get("message", "")).strip()
                if not target or not message or len(message) > 2000:
                    raise ValueError("userId and message are required")
                data = read_data()
                if target not in data.get("users", {}):
                    raise ValueError("User not found")
                selected_id = str(payload.get("messageId", ""))
                if selected_id and not any(item.get("id") == selected_id and item.get("userId") == target for item in data.get("feedback_messages", [])):
                    raise ValueError("Message not found for this user")
                telegram_api("sendMessage", {"chat_id": target, "text": message})
                for item in data.setdefault("feedback_messages", []):
                    if selected_id and item.get("userId") == target and item.get("id") == selected_id:
                        item["status"] = "answered"
                        item["answeredAt"] = datetime.now(timezone.utc).isoformat()
                        item["reply"] = message
                record_admin_action(data, str(admin["id"]), "feedback_reply", target, {"messageLength": len(message)})
                write_data(data)
                self.send_json(200, {"ok": True})
            elif path == "/admin/feedback/status":
                admin = require_admin(self)
                message_id = str(payload.get("messageId", ""))
                status = str(payload.get("status", ""))
                if status not in ("new", "closed"):
                    raise ValueError("Invalid message status")
                data = read_data()
                item = next((entry for entry in data.get("feedback_messages", []) if entry.get("id") == message_id), None)
                if not item:
                    raise ValueError("Message not found")
                item["status"] = status
                record_admin_action(data, str(admin["id"]), "feedback_status", str(item["userId"]), {"messageId": message_id, "status": status})
                write_data(data)
                self.send_json(200, {"ok": True, "status": status})
            elif path == "/admin/admins":
                admin = require_admin(self)
                target_id = str(payload.get("telegramId", "")).strip()
                if not target_id.isdigit():
                    raise ValueError("Telegram ID must contain digits only")
                configured_ids = {
                    value.strip() for value in (
                        os.getenv("ADMIN_TELEGRAM_ID", "") + "," + os.getenv("ADMIN_TELEGRAM_IDS", "")
                    ).split(",") if value.strip()
                }
                data = read_data()
                data.setdefault("admins", {})[target_id] = {
                    "telegramId": target_id,
                    "addedBy": str(admin["id"]),
                    "addedAt": datetime.utcnow().isoformat(),
                }
                record_admin_action(data, str(admin["id"]), "admin_granted", target_id)
                write_data(data)
                self.send_json(200, {"ok": True, "telegramId": target_id, "alreadyConfigured": target_id in configured_ids})
            elif path == "/admin/admins/remove":
                admin = require_admin(self)
                target_id = str(payload.get("telegramId", "")).strip()
                if target_id == os.getenv("ADMIN_TELEGRAM_ID"):
                    raise ValueError("The primary administrator cannot be removed from the panel")
                data = read_data()
                if target_id not in data.get("admins", {}):
                    raise ValueError("Administrator not found in managed administrators")
                data["admins"].pop(target_id)
                record_admin_action(data, str(admin["id"]), "admin_revoked", target_id)
                write_data(data)
                self.send_json(200, {"ok": True, "telegramId": target_id})
            else:
                self.send_error(404, "Not found")
        except PermissionError as error:
            self.send_json(403, {"error": str(error)})
        except (ValueError, KeyError, json.JSONDecodeError) as error:
            self.send_json(400, {"error": str(error)})
        except Exception as error:
            self.send_json(502, {"error": f"External service unavailable: {error}"})

    def do_DELETE(self) -> None:
        if urllib.parse.urlparse(self.path).path != "/api/account":
            self.send_error(404, "Not found")
            return
        try:
            user_id = self.payload().get("userId", "local")
            init_data = self.headers.get("X-Telegram-Init-Data", "")
            if os.getenv("BOT_TOKEN"):
                user_id = str(validate_telegram_init_data(init_data)["id"])
            data = read_data()
            data["users"].pop(user_id, None)
            data["invitations"] = {token: item for token, item in data.get("invitations", {}).items() if item.get("ownerId") != user_id and item.get("acceptedBy") != user_id}
            write_data(data)
            self.send_json(200, {"deleted": True})
        except (ValueError, json.JSONDecodeError) as error:
            self.send_json(400, {"error": str(error)})


if __name__ == "__main__":
    storage.initialize(DATA_FILE)
    port = int(os.getenv("PORT", "8000"))
    print(f"Astro App running at http://127.0.0.1:{port}")
    host = os.getenv("HOST", "127.0.0.1")
    ThreadingHTTPServer((host, port), Handler).serve_forever()
