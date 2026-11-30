"""Готовит компактный cases.parquet для дашборда из обезличенного CSV.

Всё, что раньше считалось при каждом старте приложения (даты, классы решений,
тип производства, ключи дедупликации), считается здесь один раз.
Parquet с категориальными колонками весит меньше и грузится в разы быстрее CSV.

Запуск: python scripts/prepare_data.py cases_clean.csv.gz cases.parquet
"""
import sys

import pandas as pd


def classify_decision(text) -> str:
    if pd.isna(text):
        return "Не указано"
    t = str(text).upper()
    if "ПОДСУДНОСТ" in t:
        return "Передано по подсудности"
    if "ПРЕКРАЩ" in t:
        return "Прекращено"
    if "ОПРАВД" in t:
        return "Оправдан"
    if "ПРИГОВОР" in t and "УСЛОВН" in t:
        return "Приговор (условно)"
    if "ПРИГОВОР" in t:
        return "Приговор (реально)"
    return "Другое"


def get_case_stage(num) -> str:
    if pd.isna(num):
        return "Прочее"
    s = str(num).strip()
    if s.startswith("1-"):
        return "1-я инстанция (по существу)"
    if s.startswith(("22К-", "22к-")):
        return "Апелляция (мера пресечения)"
    if s.startswith(("22-", "10-")):
        return "Апелляция (по существу)"
    if s.startswith(("7У-", "7у-")):
        return "Кассация"
    if s.startswith(("4/", "3/")):
        return "Материалы (арест, УДО, исполнение)"
    return "Прочее"


INSTANCE_RU = {"FIRST": "1-я инстанция", "APPELLATION": "Апелляция", "CASSATION": "Кассация"}

KEEP = [
    "УИД", "base_case_id", "dedup_key", "Номер дела", "Тип_производства",
    "Суд", "Регион", "Инстанция", "Инстанция_рус", "Судья",
    "Дата поступления", "Дата решения", "days_to_decision",
    "Решение", "decision_class", "is_verdict", "Статьи", "clean_articles",
    "Обвиняемый", "source_file",
]
CATEGORIES = [
    "Суд", "Регион", "Инстанция", "Инстанция_рус", "Судья",
    "decision_class", "Тип_производства", "source_file", "clean_articles",
]


def main(src: str, dst: str) -> None:
    df = pd.read_csv(src, dtype=str, low_memory=False)

    df["Дата поступления"] = pd.to_datetime(df["Дата поступления"], errors="coerce")
    df["Дата решения"] = pd.to_datetime(df["Дата решения"], errors="coerce")
    df["days_to_decision"] = pd.to_numeric(df["days_to_decision"], errors="coerce").astype("float32")

    df["decision_class"] = df["Решение"].map(classify_decision)
    df["is_verdict"] = df["Решение"].str.contains("ПРИГОВОР", case=False, na=False)
    df["Суд"] = df["Суд"].fillna("Суд не указан")
    df["Регион"] = df["Регион"].fillna("Регион не указан")
    df["Инстанция_рус"] = df["Инстанция"].map(INSTANCE_RU).fillna(df["Инстанция"])
    df["Тип_производства"] = df["Номер дела"].map(get_case_stage)

    for col in ["Обвиняемый", "dedup_key", "clean_articles", "Номер дела", "УИД", "base_case_id"]:
        df[col] = df[col].fillna("")

    df = df[KEEP]
    for col in CATEGORIES:
        df[col] = df[col].astype("category")

    df.to_parquet(dst, index=False, compression="zstd")
    print(f"OK: {len(df)} строк, {df.memory_usage(deep=True).sum() / 2**20:.1f} MB в памяти -> {dst}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
