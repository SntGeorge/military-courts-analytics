import re
import streamlit as st
import pandas as pd
import plotly.express as px

st.set_page_config(page_title="Судебная аналитика", page_icon="⚖️", layout="wide")

st.markdown("""
<style>
    div[data-testid="stMetric"] {
        background-color: #f8f9fa;
        border: 1px solid #e9ecef;
        padding: 15px 20px;
        border-radius: 10px;
    }
    @media (prefers-color-scheme: dark) {
        div[data-testid="stMetric"] {
            background-color: #1e2127;
            border: 1px solid #2e333d;
        }
    }
</style>
""", unsafe_allow_html=True)

ARTICLE_LABELS = {
    "332": "332 — Неисполнение приказа",
    "333": "333 — Сопротивление начальнику",
    "334": "334 — Насильственные действия в отношении начальника",
    "335": "335 — Нарушение уставных правил",
    "336": "336 — Оскорбление военнослужащего",
    "337": "337 — Самовольное оставление части",
    "338": "338 — Дезертирство",
    "339": "339 — Уклонение от службы",
    "346": "346 — Умышленное уничтожение военного имущества",
    "105": "105 — Убийство",
    "111": "111 — Умышленное причинение тяжкого вреда здоровью",
    "158": "158 — Кража",
    "159": "159 — Мошенничество",
    "161": "161 — Грабеж",
    "162": "162 — Разбой",
    "163": "163 — Вымогательство",
    "222": "222 — Незаконный оборот оружия",
    "228": "228 — Незаконный оборот наркотиков",
    "228.1": "228.1 — Сбыт наркотиков",
    "275": "275 — Государственная измена",
    "286": "286 — Превышение должностных полномочий",
    "290": "290 — Получение взятки",
    "291": "291 — Дача взятки",
    "327": "327 — Подделка документов",
}


def format_article(code: str) -> str:
    code = str(code).strip()
    return ARTICLE_LABELS.get(code, f"ст. {code} УК РФ")


def fmt_int(n) -> str:
    try:
        return f"{int(n):,}".replace(",", " ")
    except (TypeError, ValueError):
        return "—"


def split_articles(value) -> list[str]:
    if pd.isna(value):
        return []
    return [a.strip() for a in str(value).split(",") if a.strip()]


def vc_nonzero(series: pd.Series) -> pd.Series:
    """value_counts без нулевых категорий (у категориальных колонок они остаются после фильтров)."""
    vc = series.value_counts()
    return vc[vc > 0]


def filter_valid_days(series: pd.Series, upper: int = 730) -> pd.Series:
    s = pd.to_numeric(series, errors="coerce")
    return s[(s >= 0) & (s <= upper)]


@st.cache_resource(show_spinner="Загружаю данные…")
def load_data() -> pd.DataFrame:
    """Один общий DataFrame на все сессии.

    cache_resource не копирует объект при каждом обращении (в отличие от cache_data),
    поэтому память не растёт с числом пользователей и перезапусков.
    Код ниже не должен менять df на месте — только фильтровать.
    Все производные колонки заранее посчитаны в scripts/prepare_data.py.
    """
    return pd.read_parquet("cases.parquet")


df = load_data()

st.title("⚖️ Аналитика судебных дел военнослужащих")
st.caption("Публичная версия: ФИО подсудимых, номера дел и УИД заменены псевдонимами, стороны процесса и ссылки на карточки удалены.")

# --- БОКОВАЯ ПАНЕЛЬ ФИЛЬТРОВ ---
st.sidebar.header("🎛️ Фильтры выборки")

valid_dates = df["Дата поступления"].dropna()
if not valid_dates.empty:
    min_d, max_d = valid_dates.min().date(), valid_dates.max().date()
    date_range = st.sidebar.date_input(
        "Период поступления дела:",
        value=(min_d, max_d),
        min_value=min_d,
        max_value=max_d,
    )
else:
    date_range = None

all_articles = sorted({
    art for arts in df["clean_articles"].cat.categories.map(split_articles)
    for art in arts
})
selected_articles = st.sidebar.multiselect(
    "Статьи УК РФ (дело содержит):",
    options=all_articles,
    format_func=format_article,
    default=[],
)

stages = sorted(df["Тип_производства"].dropna().unique())
selected_stages = st.sidebar.multiselect("Тип производства:", options=stages, default=[])

instances = sorted(df["Инстанция_рус"].dropna().unique())
selected_instances = st.sidebar.multiselect("Инстанция:", options=instances, default=[])

regions = sorted(df["Регион"].dropna().unique())
selected_regions = st.sidebar.multiselect("Регион:", options=regions, default=[])

decision_classes = sorted(df["decision_class"].dropna().unique())
selected_classes = st.sidebar.multiselect("Тип решения:", options=decision_classes, default=[])

search_query = st.sidebar.text_input("🔎 Поиск (суд, судья):")

if st.sidebar.button("♻️ Сбросить фильтры"):
    st.rerun()

# --- ПРИМЕНЕНИЕ ФИЛЬТРОВ ---
filtered_df = df

if date_range and isinstance(date_range, (tuple, list)) and len(date_range) == 2:
    start_d, end_d = pd.to_datetime(date_range[0]), pd.to_datetime(date_range[1])
    filtered_df = filtered_df[
        (filtered_df["Дата поступления"] >= start_d) &
        (filtered_df["Дата поступления"] <= end_d)
    ]

if selected_articles:
    art_pattern = r"(?:^|,\s*)(?:" + "|".join(re.escape(a) for a in selected_articles) + r")(?:,|$)"
    filtered_df = filtered_df[
        filtered_df["clean_articles"].astype(str).str.contains(art_pattern, regex=True, na=False)
    ]

if selected_stages:
    filtered_df = filtered_df[filtered_df["Тип_производства"].isin(selected_stages)]

if selected_instances:
    filtered_df = filtered_df[filtered_df["Инстанция_рус"].isin(selected_instances)]

if selected_regions:
    filtered_df = filtered_df[filtered_df["Регион"].isin(selected_regions)]

if selected_classes:
    filtered_df = filtered_df[filtered_df["decision_class"].isin(selected_classes)]

if search_query:
    q = search_query.strip()
    mask = (
        filtered_df["Суд"].fillna("").astype(str).str.contains(q, case=False, na=False, regex=False) |
        filtered_df["Судья"].fillna("").astype(str).str.contains(q, case=False, na=False, regex=False) |
        filtered_df["Номер дела"].fillna("").astype(str).str.contains(q, case=False, na=False, regex=False) |
        filtered_df["УИД"].fillna("").astype(str).str.contains(q, case=False, na=False, regex=False)
    )
    filtered_df = filtered_df[mask]

# --- ВЕРХНИЕ МЕТРИКИ ---
substantive_first = filtered_df[
    (filtered_df["Инстанция"] == "FIRST") &
    (filtered_df["Тип_производства"] == "1-я инстанция (по существу)") &
    (filtered_df["decision_class"] != "Передано по подсудности")
]

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Всего карточек (актов)", fmt_int(len(filtered_df)))
c2.metric("Дел 1-й инст. по существу", fmt_int(substantive_first["dedup_key"].nunique()))
base_uid_cnt = filtered_df["base_case_id"].nunique() if "base_case_id" in filtered_df.columns else 0
c3.metric("Уникальных базовых УИД", fmt_int(base_uid_cnt))

valid_days = filter_valid_days(filtered_df["days_to_decision"])
median_val = int(valid_days.median()) if len(valid_days) else 0
c4.metric("Медианный срок", f"{median_val} дн.")
c5.metric("Уникальных обвиняемых", fmt_int(filtered_df[filtered_df["Обвиняемый"] != ""]["Обвиняемый"].nunique()))

st.divider()

tab1, tab2, tab3, tab4, tab6 = st.tabs(key="main_tabs", on_change="rerun", tabs=[
    "📊 Общая картина",
    "👤 Подсудимые (Статистика)",
    "🏛️ Аналитика по судам",
    "🗂️ Карточка дела",
    "📋 Полная таблица и выгрузка",
])

# ==================== ВКЛАДКА 1: ОБЩАЯ КАРТИНА ====================
with tab1:
    if tab1.open:
        st.subheader("Динамика поступления дел по месяцам")
        ts_df = filtered_df.dropna(subset=["Дата поступления"]).copy()
        if not ts_df.empty:
            ts_df["Месяц"] = ts_df["Дата поступления"].dt.to_period("M").astype(str)
            monthly = (
                ts_df.groupby(["Месяц", "Инстанция_рус"], observed=True)
                .size().reset_index(name="Количество")
            )
            fig_time = px.bar(
                monthly, x="Месяц", y="Количество", color="Инстанция_рус",
                barmode="stack", template="plotly_white",
                color_discrete_sequence=px.colors.qualitative.Set2,
                labels={"Инстанция_рус": "Инстанция"},
            )
            st.plotly_chart(fig_time, width="stretch")

        col_a, col_b = st.columns(2)
        with col_a:
            st.subheader("Топ-15 регионов по числу актов")
            top_reg = vc_nonzero(filtered_df["Регион"]).head(15).reset_index()
            top_reg.columns = ["Регион", "Количество"]
            fig_reg = px.bar(
                top_reg, x="Количество", y="Регион", orientation="h",
                template="plotly_white", color_discrete_sequence=px.colors.sequential.Teal_r,
            )
            fig_reg.update_layout(yaxis={"categoryorder": "total ascending"})
            st.plotly_chart(fig_reg, width="stretch")

        with col_b:
            st.subheader("Структура производств (по номерам дел)")
            stage_counts = vc_nonzero(filtered_df["Тип_производства"]).reset_index()
            stage_counts.columns = ["Тип", "Количество"]
            fig_st = px.pie(
                stage_counts, values="Количество", names="Тип", hole=0.45,
                template="plotly_white", color_discrete_sequence=px.colors.qualitative.Pastel,
            )
            st.plotly_chart(fig_st, width="stretch")

        col_c, col_d = st.columns(2)
        with col_c:
            st.subheader("Топ-15 комбинаций статей в делах")
            comb = filtered_df["clean_articles"].astype(str).replace("", "Не указано").value_counts().head(15).reset_index()
            comb.columns = ["Статьи", "Количество"]
            fig_comb = px.bar(
                comb, x="Количество", y="Статьи", orientation="h",
                template="plotly_white", color_discrete_sequence=px.colors.sequential.Blues_r,
            )
            fig_comb.update_layout(yaxis={"categoryorder": "total ascending"})
            st.plotly_chart(fig_comb, width="stretch")

        with col_d:
            st.subheader("Длительность рассмотрения дел (дней)")
            days_plot_df = filtered_df[filtered_df["days_to_decision"].between(0, 365, inclusive="both")]
            if not days_plot_df.empty:
                fig_days = px.histogram(
                    days_plot_df, x="days_to_decision", nbins=45, color="Инстанция_рус",
                    template="plotly_white", color_discrete_sequence=px.colors.qualitative.Set2,
                    labels={"days_to_decision": "Дней от поступления до решения", "Инстанция_рус": "Инстанция"},
                )
                st.plotly_chart(fig_days, width="stretch")


# ==================== ВКЛАДКА 2: ПОДСУДИМЫЕ ====================
with tab2:
    if tab2.open:
        st.subheader("👤 Аналитика по подсудимым: чистый подсчет без дублей инстанций")
        st.caption(
            "Методика: повторными считаются отдельные уголовные дела 1-й инстанции по существу (1-...) "
            "без апелляций, материалов об аресте и передач по подсудности."
        )

        acc_all = filtered_df[filtered_df["Обвиняемый"] != ""].copy()
        clean_first = acc_all[
            (acc_all["Инстанция"] == "FIRST") &
            (acc_all["Тип_производства"] == "1-я инстанция (по существу)") &
            (acc_all["decision_class"] != "Передано по подсудности")
        ].drop_duplicates(subset=["Обвиняемый", "Номер дела"]).copy()

        total_acts = len(filtered_df)
        unique_people = acc_all["Обвиняемый"].nunique()
        hidden_acts = (filtered_df["Обвиняемый"] == "").sum()
        hidden_pct = (hidden_acts / total_acts * 100) if total_acts else 0

        transitions = []
        gaps_days = []
        real_repeat_people = set()

        if not clean_first.empty:
            cand_counts = (
                clean_first.drop_duplicates(subset=["Обвиняемый", "Номер дела"])
                .groupby("Обвиняемый")["Номер дела"].nunique()
            )
            cand_names = cand_counts[cand_counts > 1].index
            real_repeat_people = set(cand_names)
            rep_df = clean_first[clean_first["Обвиняемый"].isin(cand_names)].sort_values(
                ["Обвиняемый", "Дата поступления"]
            )

            # Векторно вместо цикла по людям: сравниваем каждое дело со следующим делом того же человека.
            arts = rep_df["clean_articles"].astype(str).replace("", "Не указана")
            by_person = rep_df.groupby("Обвиняемый", sort=False)
            next_arts = arts.groupby(rep_df["Обвиняемый"], sort=False).shift(-1)
            next_dates = by_person["Дата поступления"].shift(-1)
            pair_ok = next_arts.notna() & rep_df["Дата поступления"].notna() & next_dates.notna()
            transitions = (arts[pair_ok] + " → " + next_arts[pair_ok]).tolist()
            diffs = (next_dates[pair_ok] - rep_df.loc[pair_ok, "Дата поступления"]).dt.days
            gaps_days = diffs[(diffs >= 0) & (diffs <= 1825)].tolist()

        repeat_count = len(real_repeat_people)
        repeat_pct = (repeat_count / unique_people * 100) if unique_people else 0

        pm1, pm2, pm3, pm4 = st.columns(4)
        pm1.metric("Уникальных подсудимых", fmt_int(unique_people))
        pm2.metric("Повторных (2+ дела)", f"{fmt_int(repeat_count)} ({repeat_pct:.1f}%)")
        pm3.metric("Индекс анонимности (скрыто ФИО)", f"{hidden_pct:.1f}%")
        pm4.metric("Чистых дел 1-й инст. с ФИО", fmt_int(len(clean_first)))

        if transitions:
            vc_tr = pd.Series(transitions).value_counts()
            top_transition = vc_tr.index[0]
            top_transition_cnt = vc_tr.iloc[0]
        else:
            top_transition = "—"
            top_transition_cnt = 0
        median_gap = int(pd.Series(gaps_days).median()) if gaps_days else None

        with st.container(border=True):
            st.markdown("#### 💡 Выявленные закономерности (очищено от связанных актов)")
            insights = []
            if unique_people > 0:
                insights.append(
                    f"• **Уровень повторных судов:** **{repeat_pct:.1f}%** от распознанных подсудимых "
                    f"(**{fmt_int(repeat_count)}** чел.) имеют два и более отдельных уголовных дела по существу "
                    f"(без учёта апелляций и материалов)."
                )
            if transitions:
                insights.append(
                    f"• **Главный сценарий повторных дел:** самый частый переход квалификаций — "
                    f"**«{top_transition}»** (**{fmt_int(top_transition_cnt)}** случаев с известными датами)."
                )
            if median_gap is not None:
                insights.append(
                    f"• **Скорость возврата в суд:** медианный интервал (по делам с известными датами, ≤5 лет) "
                    f"составляет **{median_gap} дн.** (~{median_gap / 30.4:.1f} мес.)."
                )
            if total_acts > 0:
                insights.append(
                    f"• **Сокрытие данных судами:** в **{hidden_pct:.1f}%** актов (**{fmt_int(hidden_acts)}** из {fmt_int(total_acts)}) "
                    f"ФИО подсудимого скрыто или отсутствует."
                )
            st.markdown("\n\n".join(insights))

        st.markdown("---")
        st.markdown("#### 📈 Динамика появления уникальных подсудимых и скрытых дел по месяцам")
        ts_people = filtered_df.dropna(subset=["Дата поступления"]).copy()
        if not ts_people.empty:
            ts_people["Месяц"] = ts_people["Дата поступления"].dt.to_period("M").astype(str)
            open_m = (
                ts_people[ts_people["Обвиняемый"] != ""]
                .groupby("Месяц")["Обвиняемый"].nunique()
                .reset_index(name="Количество")
            )
            open_m["Категория"] = "Уникальные подсудимые (ФИО открыто)"
            hid_m = (
                ts_people[ts_people["Обвиняемый"] == ""]
                .groupby("Месяц")["dedup_key"].nunique()
                .reset_index(name="Количество")
            )
            hid_m["Категория"] = "Дела со скрытым ФИО"
            combined_m = pd.concat([open_m, hid_m], ignore_index=True)
            fig_growth = px.bar(
                combined_m, x="Месяц", y="Количество", color="Категория",
                barmode="stack", template="plotly_white",
                color_discrete_map={
                    "Уникальные подсудимые (ФИО открыто)": "#2b8a3e",
                    "Дела со скрытым ФИО": "#adb5bd",
                },
            )
            st.plotly_chart(fig_growth, width="stretch")

        pc1, pc2 = st.columns(2)
        with pc1:
            st.markdown("#### Топ-10 статей по числу уникальных подсудимых")
            art_people = (
                acc_all.assign(st=acc_all["clean_articles"].str.split(","))
                .explode("st")
                .assign(st=lambda d: d["st"].astype(str).str.strip())
            )
            art_people = art_people[art_people["st"] != ""]
            if not art_people.empty:
                top_art_p = (
                    art_people.groupby("st")["Обвиняемый"]
                    .nunique().nlargest(10).reset_index(name="Подсудимых")
                )
                top_art_p["Статья"] = top_art_p["st"].map(format_article)
                fig_ap = px.bar(
                    top_art_p, x="Подсудимых", y="Статья", orientation="h",
                    template="plotly_white", color_discrete_sequence=px.colors.sequential.Teal_r,
                )
                fig_ap.update_layout(yaxis={"categoryorder": "total ascending"})
                st.plotly_chart(fig_ap, width="stretch")

        with pc2:
            st.markdown("#### Топ-10 регионов по числу уникальных подсудимых")
            top_reg_p = (
                acc_all.groupby("Регион", observed=True)["Обвиняемый"]
                .nunique().nlargest(10).reset_index(name="Подсудимых")
            )
            fig_rp = px.bar(
                top_reg_p, x="Подсудимых", y="Регион", orientation="h",
                template="plotly_white", color_discrete_sequence=px.colors.sequential.Blues_r,
            )
            fig_rp.update_layout(yaxis={"categoryorder": "total ascending"})
            st.plotly_chart(fig_rp, width="stretch")

        if transitions:
            st.markdown("---")
            st.markdown("#### 🔄 Переходы квалификаций при повторных делах")
            ec1, ec2 = st.columns([1.2, 1])
            with ec1:
                trans_df = pd.Series(transitions).value_counts().head(12).reset_index()
                trans_df.columns = ["Переход_статей", "Случаев"]
                fig_tr = px.bar(
                    trans_df, x="Случаев", y="Переход_статей", orientation="h",
                    template="plotly_white", color_discrete_sequence=["#d9480f"],
                )
                fig_tr.update_layout(yaxis={"categoryorder": "total ascending"})
                st.plotly_chart(fig_tr, width="stretch")
            with ec2:
                if gaps_days:
                    fig_gap = px.histogram(
                        pd.DataFrame({"Дней_между_делами": gaps_days}),
                        x="Дней_между_делами", nbins=30,
                        title="Интервал между первым и повторным делом (дней)",
                        template="plotly_white", color_discrete_sequence=["#e67700"],
                    )
                    st.plotly_chart(fig_gap, width="stretch")

        st.markdown("---")
        st.markdown("#### 📋 Сводный реестр уникальных подсудимых (1 строка = 1 человек)")
        rf1, rf2 = st.columns([2, 1])
        with rf1:
            p_search = st.text_input("🔎 Поиск по ID подсудимого:", key="accused_registry_search")
        with rf2:
            only_real_rep = st.checkbox("Только с несколькими делами по существу (2+ дела)")

        if not acc_all.empty:
            acc_all["substantive_key"] = acc_all["Номер дела"].where(
                (acc_all["Инстанция"] == "FIRST") &
                (acc_all["Тип_производства"] == "1-я инстанция (по существу)") &
                (acc_all["decision_class"] != "Передано по подсудности")
            )
            registry = (
                acc_all.sort_values("Дата поступления")
                .groupby("Обвиняемый")
                .agg(
                    Дел_по_существу=("substantive_key", "nunique"),
                    Всего_карточек=("УИД", "count"),
                    Первое_дело=("Дата поступления", "min"),
                    Последнее_дело=("Дата поступления", "max"),
                    Статьи=("clean_articles", lambda x: "; ".join(sorted(set(a for a in x if a)))),
                    Регионы=("Регион", lambda x: ", ".join(sorted(set(str(r) for r in x if pd.notna(r))))),
                )
                .reset_index()
                .sort_values(["Дел_по_существу", "Последнее_дело"], ascending=[False, False])
            )
            registry["Первое_дело"] = registry["Первое_дело"].dt.strftime("%Y-%m-%d")
            registry["Последнее_дело"] = registry["Последнее_дело"].dt.strftime("%Y-%m-%d")
            if only_real_rep:
                registry = registry[registry["Обвиняемый"].isin(real_repeat_people)]
            if p_search:
                registry = registry[
                    registry["Обвиняемый"].str.contains(p_search.strip(), case=False, na=False, regex=False)
                ]
            st.write(f"В реестре показано: {fmt_int(len(registry))} чел.")
            st.dataframe(registry.head(1000), width="stretch", hide_index=True)


# ==================== ВКЛАДКА 3: АНАЛИТИКА ПО СУДАМ ====================
with tab3:
    if tab3.open:
        st.subheader("Детальный разбор конкретного суда")
        court_counts = vc_nonzero(filtered_df["Суд"])
        if court_counts.empty:
            st.warning("Нет данных под выбранные фильтры.")
        else:
            court_options = [f"{name} ({cnt} актов)" for name, cnt in court_counts.items()]
            court_map = {f"{name} ({cnt} актов)": name for name, cnt in court_counts.items()}
            selected_court_label = st.selectbox("Выберите суд для анализа:", options=court_options)
            selected_court = court_map[selected_court_label]
            court_df = filtered_df[filtered_df["Суд"] == selected_court]

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Всего актов в суде", fmt_int(len(court_df)))
            m2.metric("Судей (по делам)", fmt_int(court_df["Судья"].dropna().nunique()))
            c_days = filter_valid_days(court_df["days_to_decision"])
            m3.metric("Медианный срок", f"{int(c_days.median())} дн." if len(c_days) else "—")
            verdicts = int(court_df["is_verdict"].sum())
            pct = (verdicts / len(court_df) * 100) if len(court_df) else 0
            m4.metric("Вынесено приговоров", f"{verdicts} ({pct:.0f}%)")

            st.markdown("---")
            sc1, sc2 = st.columns(2)
            with sc1:
                st.markdown("#### Нагрузка и скорость по судьям")
                judges_stats = (
                    court_df.dropna(subset=["Судья"])
                    .groupby("Судья", observed=True)
                    .agg(
                        Актов=("УИД", "count"),
                        Приговоров=("is_verdict", "sum"),
                        Медиана_дней=("days_to_decision", lambda x: filter_valid_days(x).median()),
                    )
                    .reset_index()
                    .sort_values("Актов", ascending=False)
                )
                judges_stats["Медиана_дней"] = judges_stats["Медиана_дней"].round(0)
                st.dataframe(judges_stats, width="stretch", hide_index=True)

            with sc2:
                st.markdown("#### Статьи в этом суде")
                c_art = court_df["clean_articles"].astype(str).replace("", "Не указано").value_counts().head(10).reset_index()
                c_art.columns = ["Статьи", "Количество"]
                fig_c_art = px.bar(
                    c_art, x="Количество", y="Статьи", orientation="h",
                    template="plotly_white", color_discrete_sequence=["#2b8a3e"],
                )
                fig_c_art.update_layout(yaxis={"categoryorder": "total ascending"})
                st.plotly_chart(fig_c_art, width="stretch")


# ==================== ВКЛАДКА 4: КАРТОЧКА ДЕЛА (ДОСЬЕ) ====================
with tab4:
    if tab4.open:
        st.subheader("Детальный просмотр дела и всех связанных карточек")
        st.caption("Связывает все инстанции по базовому УИД, а также находит все дела этого же обвиняемого в базе.")
        if filtered_df.empty:
            st.warning("По текущим фильтрам дел не найдено.")
        else:
            preview_df = filtered_df.head(500).reset_index(drop=True)
            preview_df["_row_id"] = preview_df.index
            preview_df["_label"] = (
                preview_df["Номер дела"].fillna("Б/Н") + " | " +
                preview_df["Обвиняемый"].replace("", "ФИО скрыто") + " | " +
                preview_df["Суд"].astype(str) + " #" + preview_df["_row_id"].astype(str)
            )
            selected_idx = st.selectbox(
                "Выберите судебный акт (показаны первые 500 из выборки):",
                options=preview_df["_row_id"].tolist(),
                format_func=lambda i: preview_df.loc[preview_df["_row_id"] == i, "_label"].iloc[0],
            )
            selected_row = preview_df[preview_df["_row_id"] == selected_idx].iloc[0]
            base_id = selected_row["base_case_id"]
            accused_name = selected_row["Обвиняемый"]

            if accused_name:
                cond = (df["Обвиняемый"] == accused_name)
                if base_id:
                    cond = cond | (df["base_case_id"] == base_id)
                related_cases = df[cond].sort_values("Дата поступления")
            elif base_id:
                related_cases = df[df["base_case_id"] == base_id].sort_values("Дата поступления")
            else:
                related_cases = df[df["УИД"] == selected_row["УИД"]].sort_values("Дата поступления")

            st.info(f"Найдено связанных карточек (по УИД и обвиняемому): {len(related_cases)}")

            for _, row in related_cases.iterrows():
                with st.container(border=True):
                    h1, h2, h3 = st.columns([2, 2, 1])
                    h1.markdown(f"{row['Тип_производства']} ({row['Номер дела']})")
                    h2.markdown(f"Суд: {row['Суд']}")
                    h3.markdown(f"Регион: {row['Регион']}")

                    d1, d2, d3, d4 = st.columns(4)
                    d1.write("Поступило: " + (row["Дата поступления"].strftime("%Y-%m-%d") if pd.notna(row["Дата поступления"]) else "—"))
                    d2.write("Решение: " + (row["Дата решения"].strftime("%Y-%m-%d") if pd.notna(row["Дата решения"]) else "В процессе"))
                    days = row.get("days_to_decision")
                    d3.write(f"Срок: {int(days)} дн." if pd.notna(days) and days >= 0 else "Срок: —")
                    d4.write(f"Судья: {row['Судья'] if pd.notna(row['Судья']) else 'Не указан'}")

                    st.write(f"Итог: {row['Решение'] if pd.notna(row['Решение']) else 'Решение еще не вынесено'}")
                    raw_codes = split_articles(row["clean_articles"])
                    if raw_codes:
                        st.write("Статьи: " + " • ".join([format_article(c) for c in raw_codes]))
                    st.markdown(f"Подсудимый (ID): {row['Обвиняемый'] or 'ФИО скрыто судом'}")
                    st.caption(f"УИД: {row['УИД']} | Источник: {row.get('source_file', '—')}")


# ==================== ВКЛАДКА 6: ПОЛНАЯ ТАБЛИЦА ====================
with tab6:
    if tab6.open:
        st.subheader("Реестр судебных актов")
        cols_to_show = [
            "Номер дела", "Тип_производства", "Обвиняемый", "Инстанция_рус",
            "Дата поступления", "Дата решения", "days_to_decision",
            "Регион", "Суд", "Судья", "Статьи", "Решение", "УИД",
        ]
        st.dataframe(filtered_df[cols_to_show].head(1000), width="stretch", hide_index=True)
        st.caption("Отображаются первые 1000 строк для быстрой работы. Полную выборку можно скачать в CSV (открывается в Excel):")
        export_df = filtered_df[cols_to_show]
        st.download_button(
            label="📥 Скачать выборку в CSV (для Excel)",
            # CSV собирается только по клику, а не при каждом обновлении страницы.
            data=lambda: export_df.to_csv(index=False).encode("utf-8-sig"),
            file_name="filtered_cases.csv",
            mime="text/csv",
        )