"""Deterministic 22-Arcana Destiny Matrix (documented in docs/DESTINY_MATRIX.md)."""
from __future__ import annotations

from datetime import date
import re

METHOD = "expanded-octagram-digit-sum-v1"
ARCANA = (
    "", "Маг", "Верховная Жрица", "Императрица", "Император", "Иерофант",
    "Влюблённые", "Колесница", "Справедливость", "Отшельник", "Колесо Фортуны",
    "Сила", "Повешенный", "Смерть", "Умеренность", "Дьявол", "Башня",
    "Звезда", "Луна", "Солнце", "Суд", "Мир", "Шут",
)
KEYWORDS = (
    "", "инициатива и мастерство", "наблюдательность и интуиция", "созидание и забота",
    "структура и ответственность", "обучение и ценности", "выбор и отношения",
    "движение и воля", "равновесие и честность", "тишина и исследование",
    "циклы и перемены", "мягкая сила и выдержка", "новый взгляд и пауза",
    "завершение и обновление", "мера и согласование", "желания и привязанности",
    "пересмотр основы", "надежда и ориентиры", "чувства и неопределённость",
    "ясность и радость", "пробуждение и итоги", "целостность и широкий взгляд",
    "свобода и новое начало",
)


def reduce_22(value: int) -> int:
    """Keep 1..22; recursively sum decimal digits above 22. Zero maps to 22."""
    if value < 0:
        raise ValueError("Arcana value cannot be negative")
    if value == 0:
        return 22
    while value > 22:
        value = sum(map(int, str(value)))
    return value


def calculate(birth_date: str | date) -> dict:
    if isinstance(birth_date, str) and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", birth_date):
        raise ValueError("birthDate must be YYYY-MM-DD")
    born = date.fromisoformat(birth_date) if isinstance(birth_date, str) else birth_date
    if not isinstance(born, date):
        raise ValueError("birthDate must be an ISO calendar date")

    values: dict[str, int] = {}
    formulas: dict[str, str] = {}

    def put(key: str, raw: int, formula: str) -> int:
        values[key] = reduce_22(raw)
        formulas[key] = formula
        return values[key]

    A = put("A", born.day, "день рождения")
    B = put("B", born.month, "месяц рождения")
    C = put("C", sum(map(int, f"{born.year:04d}")), "сумма цифр года")
    D = put("D", A + B + C, "A + B + C")
    E = put("E", A + B + C + D, "A + B + C + D")
    F = put("F", A + B, "A + B")
    G = put("G", B + C, "B + C")
    H = put("H", C + D, "C + D")
    I = put("I", D + A, "D + A")

    for key in ("A", "B", "C", "D", "F", "G", "H", "I"):
        first = put(f"{key}1", values[key] + E, f"{key} + E")
        put(f"{key}2", values[key] + first, f"{key} + {key}1")

    balance = put("balance", values["D1"] + values["C1"], "D1 + C1")
    heart = put("heart", values["D1"] + balance, "D1 + balance")
    money = put("money", values["C1"] + balance, "C1 + balance")
    sky = put("sky", B + D, "B + D")
    earth = put("earth", A + C, "A + C")
    personal = put("personalPurpose", sky + earth, "sky + earth")
    male = put("maleLine", F + H, "F + H")
    female = put("femaleLine", G + I, "G + I")
    social = put("socialPurpose", male + female, "maleLine + femaleLine")
    spiritual = put("spiritualPurpose", personal + social, "personalPurpose + socialPurpose")
    planetary = put("planetaryPurpose", social + spiritual, "socialPurpose + spiritualPurpose")

    return {
        "method": METHOD,
        "birthDate": born.isoformat(),
        "positions": {key: {"number": value, "arcana": ARCANA[value], "theme": KEYWORDS[value], "formula": formulas[key]} for key, value in values.items()},
        "center": "E",
        "main": ["A", "B", "C", "D", "E", "F", "G", "H", "I"],
        "relationships": ["D1", "heart", "balance"],
        "finance": ["balance", "money", "C1"],
        "purposes": ["sky", "earth", "personalPurpose", "maleLine", "femaleLine", "socialPurpose", "spiritualPurpose", "planetaryPurpose"],
        "ancestry": {"paternal": ["F", "E", "H"], "maternal": ["G", "E", "I"]},
        "talents": ["B", "B1", "B2"],
        "karmicTasks": ["D1", "D2", "D"],
        "disclaimer": "Матрица судьбы — символическая практика для размышления, а не научный прогноз или профессиональная консультация.",
    }
