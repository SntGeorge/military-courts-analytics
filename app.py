import re
import streamlit as st
import pandas as pd
import plotly.express as px

# Единая палитра: один акцентный цвет + приглушённые оттенки вместо радуги.
ACCENT = "#2f6fdf"
MUTED = "#9aa5b1"
INSTANCE_COLORS = {"1-я инстанция": "#2f6fdf", "Апелляция": "#f08c3a", "Кассация": "#9aa5b1"}
OUTCOME_COLORS = {"Приговор": "#2f6fdf", "Прекращено": "#2bb3a3", "Передано по подсудности": "#9aa5b1"}


def style_fig(fig, height=380, legend_title=None):
    """Общее оформление: читаемые шрифты, пробел как разделитель тысяч, без лишних подписей осей."""
    fig.update_layout(
        height=height,
        margin=dict(l=10, r=10, t=30, b=10),
        separators=", ",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title=legend_title),
        hoverlabel=dict(font_size=13),
        bargap=0.15,
    )
    fig.update_xaxes(title=None)
    fig.update_yaxes(title=None)
    return fig


def pct_text(v: float) -> str:
    return "<0,1%" if v < 0.1 else f"{v:.1f}%".replace(".", ",")


def style_hbar(fig, height):
    """Горизонтальные бары с подписями долей: ось X не нужна, место справа под подписи."""
    style_fig(fig, height=height)
    fig.update_layout(yaxis={"categoryorder": "total ascending"}, showlegend=False)
    fig.update_xaxes(showticklabels=False, showgrid=False,
                     range=[0, max((t.x.max() for t in fig.data if len(t.x)), default=1) * 1.18])
    fig.update_traces(textposition="outside", cliponaxis=False)
    return fig


def article_label(combo: str) -> str:
    """«158, 337» → «158 + 337»; одиночная статья → с названием."""
    parts = split_articles(combo)
    if not parts:
        return "Не указано"
    if len(parts) == 1:
        return format_article(parts[0])
    return " + ".join(parts)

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
st.caption("Открытые карточки дел военных судов РФ по ст. 332–339 и 346 УК РФ. "
           "Публичная версия: ФИО, номера дел и УИД заменены псевдонимами.")
with st.expander("ℹ️ О данных и методике"):
    st.markdown(
        "- **Источник:** карточки дел на сайтах судов (sudrf.ru), выгрузки по статьям воинских преступлений.\n"
        "- **Единицы счёта:** *акт* — одна карточка (инстанция или материал); *дело* — акты, склеенные по УИД; "
        "*подсудимый* — уникальный псевдоним человека.\n"
        "- **Повторные дела** — разные уголовные дела 1-й инстанции по существу у одного человека, без апелляций и материалов.\n"
        "- **Ограничения:** около 11% актов без ФИО (скрыто судом), исход указан не во всех карточках, "
        "реальные и условные сроки источник не различает, последний месяц выгрузки неполный.\n"
        "- **Обезличивание:** псевдонимы — хэш с одноразовой солью, обратно не восстанавливаются."
    )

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
    placeholder="Все",
)

stages = sorted(df["Тип_производства"].dropna().unique())
selected_stages = st.sidebar.multiselect("Тип производства:", options=stages, default=[], placeholder="Все")

instances = sorted(df["Инстанция_рус"].dropna().unique())
selected_instances = st.sidebar.multiselect("Инстанция:", options=instances, default=[], placeholder="Все")

regions = sorted(df["Регион"].dropna().unique())
selected_regions = st.sidebar.multiselect("Регион:", options=regions, default=[], placeholder="Все")

decision_classes = sorted(df["decision_class"].dropna().unique())
selected_classes = st.sidebar.multiselect("Тип решения:", options=decision_classes, default=[], placeholder="Все")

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
c1.metric("Судебных актов", fmt_int(len(filtered_df)),
          help="Все карточки: каждая инстанция и каждый материал — отдельная строка.")
base_uid_cnt = filtered_df["base_case_id"].nunique()
c2.metric("Уникальных дел", fmt_int(base_uid_cnt),
          help="Акты одного дела во всех инстанциях склеены по УИД.")
c3.metric("Дел по существу", fmt_int(substantive_first["dedup_key"].nunique()),
          help="Уголовные дела 1-й инстанции (номер 1-…), без материалов и передач по подсудности.")
c4.metric("Подсудимых", fmt_int(filtered_df.loc[filtered_df["Обвиняемый"] != "", "Обвиняемый"].nunique()),
          help="Уникальные люди (по псевдониму), где суд не скрыл ФИО.")
valid_days = filter_valid_days(filtered_df["days_to_decision"])
median_val = int(valid_days.median()) if len(valid_days) else 0
c5.metric("Медианный срок", f"{median_val} дн.",
          help="От поступления дела до решения; аномальные сроки > 2 лет отброшены.")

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
        dated = filtered_df.dropna(subset=["Дата поступления"])
        last_date = dated["Дата поступления"].max() if not dated.empty else None
        # Последний месяц выгрузки неполный — помечаем его, чтобы «провал» не читался как спад.
        partial_month = last_date.to_period("M") if last_date is not None and last_date.day < 28 else None

        # ---------- Главное: выводы, которые пересчитываются под фильтры
        first_sub = filtered_df[
            (filtered_df["Инстанция"] == "FIRST") &
            (filtered_df["Тип_производства"] == "1-я инстанция (по существу)")
        ]
        yearly = dated.groupby(dated["Дата поступления"].dt.year).size()
        bullets = []
        before = yearly[(yearly.index >= 2019) & (yearly.index <= 2021)]
        full_years = [y for y in yearly.index if last_date is None or y < last_date.year]
        if len(before) and full_years and before.mean() > 0:
            last_full = max(full_years)
            ratio = yearly[last_full] / before.mean()
            bullets.append(
                f"**Рост потока:** в {last_full} г. поступило {fmt_int(yearly[last_full])} актов — "
                f"в **{f"{ratio:.1f}".replace(".", ",")} раза** больше, чем в среднем за 2019–2021 ({fmt_int(before.mean())} в год)."
            )
        arts_series = filtered_df["clean_articles"].astype(str)
        if len(arts_series):
            top_art = arts_series.str.split(r",\s*").explode().replace("", pd.NA).dropna().value_counts()
            if len(top_art):
                share = arts_series.str.contains(
                    rf"(?:^|,\s*){re.escape(top_art.index[0])}(?:,|$)", regex=True
                ).mean() * 100
                bullets.append(
                    f"**Главная статья:** {format_article(top_art.index[0])} — встречается в **{share:.0f}%** актов."
                )
        known = first_sub[first_sub["decision_class"].isin(["Приговор", "Прекращено"])]
        if len(known) > 50:
            by_y = known.groupby(known["Дата поступления"].dt.year)["decision_class"].apply(
                lambda x: (x == "Прекращено").mean() * 100
            )
            by_y = by_y[by_y.index.notna()]
            if len(by_y) >= 2:
                bullets.append(
                    f"**Доля прекращённых дел** в 1-й инстанции: {by_y.iloc[0]:.0f}% в {int(by_y.index[0])} г. → "
                    f"**{by_y.iloc[-1]:.0f}%** в {int(by_y.index[-1])} г."
                )
        if bullets:
            with st.container(border=True):
                st.markdown("#### 💡 Главное")
                st.markdown("\n\n".join("• " + b for b in bullets))

        # ---------- Динамика
        st.subheader("Динамика поступления дел по месяцам")
        if not dated.empty:
            monthly = (
                dated.groupby([dated["Дата поступления"].dt.to_period("M"), "Инстанция_рус"], observed=True)
                .size().reset_index(name="Актов")
            )
            monthly["Месяц"] = monthly["Дата поступления"].dt.to_timestamp()
            fig_time = px.bar(
                monthly, x="Месяц", y="Актов", color="Инстанция_рус",
                color_discrete_map=INSTANCE_COLORS,
                category_orders={"Инстанция_рус": list(INSTANCE_COLORS)},
            )
            style_fig(fig_time, height=400)
            fig_time.update_traces(hovertemplate="%{x|%b %Y}: %{y:,} актов<extra>%{fullData.name}</extra>")
            marker = pd.Timestamp("2022-09-01")
            if monthly["Месяц"].min() < marker < monthly["Месяц"].max():
                fig_time.add_vline(x=marker, line_dash="dot", line_color=MUTED)
                fig_time.add_annotation(
                    x=marker, y=1, yref="paper", xanchor="right", showarrow=False,
                    text="сен 2022: мобилизация и поправки в УК ", font=dict(size=11, color=MUTED),
                )
            if partial_month is not None:
                pm_ts = partial_month.to_timestamp()
                fig_time.add_annotation(
                    x=pm_ts, y=monthly.loc[monthly["Месяц"] == pm_ts, "Актов"].sum(),
                    yanchor="bottom", showarrow=False, yshift=4,
                    text="неполный<br>месяц", font=dict(size=10, color=MUTED),
                )
            st.plotly_chart(fig_time, width="stretch")
            st.caption("Судебные акты, поступившие за месяц, по инстанциям. Рост начинается "
                       "с лагом в несколько месяцев после сентября 2022 — время на проверку и следствие.")

        # ---------- Исходы и сроки
        col_o, col_d = st.columns(2)
        with col_o:
            st.subheader("Исходы дел 1-й инстанции")
            outcomes = first_sub[first_sub["decision_class"].isin(list(OUTCOME_COLORS))].dropna(subset=["Дата поступления"])
            if not outcomes.empty:
                oy = (outcomes.groupby([outcomes["Дата поступления"].dt.year, "decision_class"], observed=True)
                      .size().reset_index(name="Дел"))
                oy.columns = ["Год", "Исход", "Дел"]
                oy["Доля"] = oy["Дел"] / oy.groupby("Год")["Дел"].transform("sum") * 100
                fig_out = px.bar(
                    oy, x="Год", y="Доля", color="Исход", color_discrete_map=OUTCOME_COLORS,
                    category_orders={"Исход": list(OUTCOME_COLORS)}, custom_data=["Дел"],
                )
                style_fig(fig_out, height=360)
                fig_out.update_yaxes(ticksuffix="%", range=[0, 100])
                fig_out.update_xaxes(dtick=1)
                fig_out.update_traces(hovertemplate="%{x}: %{y:.1f}% (%{customdata[0]:,} дел)<extra>%{fullData.name}</extra>")
                st.plotly_chart(fig_out, width="stretch")
                st.caption("Только дела с известным итогом. Источник не различает реальные и условные сроки.")
        with col_d:
            st.subheader("Медианный срок рассмотрения")
            dur = dated[dated["days_to_decision"].between(0, 730)]
            if not dur.empty:
                dy = (dur.groupby([dur["Дата поступления"].dt.year, "Инстанция_рус"], observed=True)["days_to_decision"]
                      .median().reset_index())
                dy.columns = ["Год", "Инстанция", "Дней"]
                fig_dur = px.line(
                    dy, x="Год", y="Дней", color="Инстанция", markers=True,
                    color_discrete_map=INSTANCE_COLORS, category_orders={"Инстанция": list(INSTANCE_COLORS)},
                )
                style_fig(fig_dur, height=360)
                fig_dur.update_xaxes(dtick=1)
                fig_dur.update_yaxes(ticksuffix=" дн.", rangemode="tozero")
                fig_dur.update_traces(hovertemplate="%{x}: %{y:.0f} дн.<extra>%{fullData.name}</extra>")
                st.plotly_chart(fig_dur, width="stretch")
                st.caption("Медиана дней от поступления до решения по году поступления. "
                           "Последний год занижен: долгие дела ещё не завершены.")

        # ---------- Структура
        col_a, col_b = st.columns(2)
        with col_a:
            st.subheader("Регионы")
            top_reg = vc_nonzero(filtered_df["Регион"]).head(12).reset_index()
            top_reg.columns = ["Регион", "Актов"]
            top_reg["Доля"] = top_reg["Актов"] / max(len(filtered_df), 1) * 100
            fig_reg = px.bar(top_reg, x="Актов", y="Регион", orientation="h",
                             text=top_reg["Доля"].map(pct_text),
                             color_discrete_sequence=[ACCENT])
            style_hbar(fig_reg, height=420)
            fig_reg.update_traces(hovertemplate="%{y}: %{x:,} актов<extra></extra>")
            st.plotly_chart(fig_reg, width="stretch")
            st.caption("Топ-12 регионов по числу актов, подпись — доля от выборки. "
                       "Это регион суда, а не место службы; без нормировки на численность.")
        with col_b:
            st.subheader("Статьи и их сочетания")
            comb = filtered_df["clean_articles"].astype(str).value_counts().head(12).reset_index()
            comb.columns = ["Статьи", "Актов"]
            comb["Метка"] = comb["Статьи"].map(article_label)
            comb["Доля"] = comb["Актов"] / max(len(filtered_df), 1) * 100
            fig_comb = px.bar(comb, x="Актов", y="Метка", orientation="h",
                              text=comb["Доля"].map(pct_text),
                              color_discrete_sequence=[ACCENT])
            style_hbar(fig_comb, height=420)
            fig_comb.update_traces(hovertemplate="%{y}: %{x:,} актов<extra></extra>")
            st.plotly_chart(fig_comb, width="stretch")
            st.caption("Топ-12 сочетаний статей в одном акте, подпись — доля от выборки.")

        st.subheader("Из чего состоят акты")
        stage_counts = vc_nonzero(filtered_df["Тип_производства"]).reset_index()
        stage_counts.columns = ["Тип", "Актов"]
        stage_counts["Доля"] = stage_counts["Актов"] / max(stage_counts["Актов"].sum(), 1) * 100
        fig_st = px.bar(stage_counts, x="Актов", y="Тип", orientation="h",
                        text=stage_counts["Доля"].map(pct_text),
                        color_discrete_sequence=[MUTED])
        style_hbar(fig_st, height=260)
        fig_st.update_traces(hovertemplate="%{y}: %{x:,} актов<extra></extra>")
        st.plotly_chart(fig_st, width="stretch")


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
        pm1.metric("Подсудимых", fmt_int(unique_people), help="Уникальные псевдонимы, где ФИО не скрыто.")
        pm2.metric("С повторными делами", fmt_int(repeat_count),
                   delta=f"{repeat_pct:.1f}% от всех".replace(".", ","), delta_color="off",
                   help="Два и более отдельных уголовных дела 1-й инстанции по существу.")
        pm3.metric("ФИО скрыто", f"{hidden_pct:.1f}%".replace(".", ","),
                   help="Доля актов, где суд не указал ФИО подсудимого.")
        pm4.metric("Дел по существу с ФИО", fmt_int(len(clean_first)),
                   help="База для подсчёта повторных дел.")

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
            ts_people["Месяц"] = ts_people["Дата поступления"].dt.to_period("M").dt.to_timestamp()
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
                barmode="stack",
                color_discrete_map={
                    "Уникальные подсудимые (ФИО открыто)": ACCENT,
                    "Дела со скрытым ФИО": MUTED,
                },
            )
            style_fig(fig_growth, height=380)
            fig_growth.update_traces(hovertemplate="%{x|%b %Y}: %{y:,}<extra>%{fullData.name}</extra>")
            st.plotly_chart(fig_growth, width="stretch")

        pc1, pc2 = st.columns(2)
        with pc1:
            st.markdown("#### Топ-10 статей по числу уникальных подсудимых")
            art_people = (
                acc_all.assign(st=acc_all["clean_articles"].astype(str).str.split(","))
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
                    color_discrete_sequence=[ACCENT],
                )
                style_fig(fig_ap, height=380)
                fig_ap.update_layout(yaxis={"categoryorder": "total ascending"})
                fig_ap.update_traces(hovertemplate="%{y}: %{x:,} чел.<extra></extra>")
                st.plotly_chart(fig_ap, width="stretch")

        with pc2:
            st.markdown("#### Топ-10 регионов по числу уникальных подсудимых")
            top_reg_p = (
                acc_all.groupby("Регион", observed=True)["Обвиняемый"]
                .nunique().nlargest(10).reset_index(name="Подсудимых")
            )
            fig_rp = px.bar(
                top_reg_p, x="Подсудимых", y="Регион", orientation="h",
                color_discrete_sequence=[ACCENT],
            )
            style_fig(fig_rp, height=380)
            fig_rp.update_layout(yaxis={"categoryorder": "total ascending"})
            fig_rp.update_traces(hovertemplate="%{y}: %{x:,} чел.<extra></extra>")
            st.plotly_chart(fig_rp, width="stretch")

        if transitions:
            st.markdown("---")
            st.markdown("#### 🔄 Переходы квалификаций при повторных делах")
            ec1, ec2 = st.columns([1.2, 1])
            with ec1:
                trans_df = pd.Series(transitions).value_counts().head(12).reset_index()
                trans_df.columns = ["Переход_статей", "Случаев"]
                trans_df["Переход_статей"] = trans_df["Переход_статей"].str.replace(", ", " + ")
                fig_tr = px.bar(
                    trans_df, x="Случаев", y="Переход_статей", orientation="h",
                    color_discrete_sequence=["#f08c3a"],
                )
                style_fig(fig_tr, height=400)
                fig_tr.update_layout(yaxis={"categoryorder": "total ascending"})
                fig_tr.update_traces(hovertemplate="%{y}: %{x:,} случаев<extra></extra>")
                st.plotly_chart(fig_tr, width="stretch")
            with ec2:
                if gaps_days:
                    gaps_m = pd.DataFrame({"Месяцев": pd.Series(gaps_days) / 30.4})
                    fig_gap = px.histogram(gaps_m, x="Месяцев", nbins=30, color_discrete_sequence=["#f08c3a"])
                    style_fig(fig_gap, height=400)
                    fig_gap.update_xaxes(title="Месяцев до следующего дела", ticksuffix=" мес.")
                    fig_gap.update_traces(hovertemplate="%{x:.0f} мес.: %{y:,} случаев<extra></extra>")
                    fig_gap.add_vline(x=pd.Series(gaps_days).median() / 30.4, line_dash="dot", line_color=MUTED,
                                      annotation_text="медиана", annotation_font_color=MUTED)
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
        court_counts = vc_nonzero(filtered_df["Суд"])
        if court_counts.empty:
            st.warning("Нет данных под выбранные фильтры.")
        else:
            st.subheader("Сравнение судов")
            courts = (
                filtered_df.groupby("Суд", observed=True)
                .agg(
                    Актов=("УИД", "count"),
                    Первая_инст=("Инстанция", lambda x: (x == "FIRST").mean() * 100),
                    Медиана_дней=("days_to_decision", lambda x: filter_valid_days(x).median()),
                    Судей=("Судья", "nunique"),
                )
                .reset_index()
                .sort_values("Актов", ascending=False)
            )
            st.dataframe(
                courts, hide_index=True, width="stretch", height=320,
                column_config={
                    "Суд": st.column_config.TextColumn("Суд", width="large"),
                    "Актов": st.column_config.ProgressColumn(
                        "Актов", format="%d", min_value=0, max_value=int(courts["Актов"].max())),
                    "Первая_инст": st.column_config.NumberColumn(
                        "1-я инстанция", format="%.0f%%", help="Доля актов 1-й инстанции: остальное — апелляция и кассация."),
                    "Медиана_дней": st.column_config.NumberColumn("Медианный срок", format="%.0f дн."),
                    "Судей": st.column_config.NumberColumn("Судей"),
                },
            )
            st.caption("Окружные и флотские суды — в основном апелляция, гарнизонные — 1-я инстанция. "
                       "Сравнивайте сроки внутри одного типа суда.")

            st.divider()
            st.subheader("Разбор конкретного суда")
            court_options = [f"{name} ({cnt:,} актов)".replace(",", " ") for name, cnt in court_counts.items()]
            court_map = dict(zip(court_options, court_counts.index))
            selected_court = court_map[st.selectbox("Суд:", options=court_options)]
            court_df = filtered_df[filtered_df["Суд"] == selected_court]

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Актов", fmt_int(len(court_df)))
            m2.metric("Судей", fmt_int(court_df["Судья"].dropna().nunique()))
            c_days = filter_valid_days(court_df["days_to_decision"])
            m3.metric("Медианный срок", f"{int(c_days.median())} дн." if len(c_days) else "—")
            first_known = court_df[
                (court_df["Тип_производства"] == "1-я инстанция (по существу)") &
                court_df["decision_class"].isin(["Приговор", "Прекращено"])
            ]
            if len(first_known) >= 20:
                m4.metric("Приговоров в 1-й инст.", f"{(first_known['decision_class'] == 'Приговор').mean() * 100:.0f}%",
                          delta=f"из {fmt_int(len(first_known))} дел", delta_color="off",
                          help="Среди дел 1-й инстанции по существу с известным итогом (приговор или прекращение).")
            else:
                m4.metric("Приговоров в 1-й инст.", "—", help="Меньше 20 дел 1-й инстанции с известным итогом — "
                          "процент был бы неустойчивым. Вероятно, это апелляционный суд.")

            sc1, sc2 = st.columns(2)
            with sc1:
                st.markdown("#### Нагрузка и скорость по судьям")
                judges_stats = (
                    court_df.dropna(subset=["Судья"])
                    .groupby("Судья", observed=True)
                    .agg(
                        Актов=("УИД", "count"),
                        Медиана_дней=("days_to_decision", lambda x: filter_valid_days(x).median()),
                    )
                    .reset_index()
                    .sort_values("Актов", ascending=False)
                )
                st.dataframe(
                    judges_stats, hide_index=True, width="stretch", height=380,
                    column_config={
                        "Судья": st.column_config.TextColumn("Судья", width="medium"),
                        "Актов": st.column_config.ProgressColumn(
                            "Актов", format="%d", min_value=0,
                            max_value=int(judges_stats["Актов"].max()) if len(judges_stats) else 1),
                        "Медиана_дней": st.column_config.NumberColumn("Медиана", format="%.0f дн."),
                    },
                )

            with sc2:
                st.markdown("#### Статьи в этом суде")
                c_art = court_df["clean_articles"].astype(str).value_counts().head(10).reset_index()
                c_art.columns = ["Статьи", "Актов"]
                c_art["Метка"] = c_art["Статьи"].map(article_label)
                fig_c_art = px.bar(c_art, x="Актов", y="Метка", orientation="h", color_discrete_sequence=[ACCENT])
                style_fig(fig_c_art, height=380)
                fig_c_art.update_layout(yaxis={"categoryorder": "total ascending"})
                fig_c_art.update_traces(hovertemplate="%{y}: %{x:,} актов<extra></extra>")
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