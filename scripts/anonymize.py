"""Готовит публичную, обезличенную копию cases_clean.csv.gz.

- ФИО подсудимого -> псевдоним «П-xxxxxxxx» (один человек = один псевдоним).
- УИД, базовый УИД и номер дела -> псевдонимы: по ним нельзя найти карточку на сайте суда.
- Удаляются: стороны процесса, ссылки на карточки, признак иностранца.

Соль случайная и нигде не сохраняется, поэтому обратно псевдонимы не восстановить.

Запуск: python anonymize.py <исходный.csv.gz> <результат.csv.gz>
"""
import hashlib
import re
import secrets
import sys

import pandas as pd

SALT = secrets.token_hex(16)

SKIP_PREFIX_MARKERS = re.compile(
    r"^(?:Военн|прокурор|помощник|ВП|адвокат|защитник|потерпевш|представител|ФКУ|УФСИН|в/ч|войсковая|заявитель)",
    flags=re.IGNORECASE,
)
FIO_PATTERN = re.compile(
    r"\b([А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)?\s+"
    r"(?:[А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)?\s+[А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)?|"
    r"[А-ЯЁ]\.\s*[А-ЯЁ]\.))"
)
CASE_PREFIX = re.compile(r"^(\d+[А-ЯЁа-яё]?[-/])")


def h(value: str, n: int = 8) -> str:
    return hashlib.sha256((SALT + value).encode()).hexdigest()[:n]


def get_accused(parties_raw) -> str:
    if pd.isna(parties_raw):
        return ""
    text = str(parties_raw).strip()
    if SKIP_PREFIX_MARKERS.search(text):
        return ""
    m = FIO_PATTERN.search(text)
    return m.group(1).strip() if m else ""


def pseudo_person(name: str) -> str:
    return f"П-{h(name)}" if name else ""


def pseudo_case_number(num) -> str:
    if pd.isna(num) or not str(num).strip():
        return ""
    s = str(num).strip()
    m = CASE_PREFIX.match(s)
    prefix = m.group(1) if m else ""
    return f"{prefix}{h(s, 6)}"


def pseudo_id(value) -> str:
    if pd.isna(value) or not str(value).strip():
        return ""
    return f"ID-{h(str(value), 10)}"


def main(src: str, dst: str) -> None:
    df = pd.read_csv(src, dtype=str, low_memory=False)

    accused = df["Стороны"].map(get_accused)
    # Ключ дедупликации считаем по реальным значениям, потом хэшируем.
    df["dedup_key"] = pseudo_id_series(
        df["Номер дела"].fillna("") + "|" + df["Суд"].fillna("") + "|" + accused
    )
    df["Обвиняемый"] = accused.map(pseudo_person)
    df["Номер дела"] = df["Номер дела"].map(pseudo_case_number)
    df["УИД"] = df["УИД"].map(pseudo_id)
    df["base_case_id"] = df["base_case_id"].map(pseudo_id)
    # Иногда ФИО попадает в поле статей («Иванов Иван Иванович - ст.335 ...»).
    df["Статьи"] = df["Статьи"].str.replace(FIO_PATTERN, "[скрыто]", regex=True)

    df = df.drop(columns=[
        "Стороны", "Ссылка на карточку", "Карточка на сайте суда", "is_foreign_suspect",
    ], errors="ignore")

    df.to_csv(dst, index=False, compression="gzip")
    print(f"OK: {len(df)} строк, {df['Обвиняемый'].replace('', pd.NA).nunique()} псевдонимов -> {dst}")


def pseudo_id_series(s: pd.Series) -> pd.Series:
    return s.map(lambda v: f"K-{h(v, 12)}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
