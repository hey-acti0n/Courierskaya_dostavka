# -*- coding: utf-8 -*-
import streamlit as st

import courier_model as mdl

st.set_page_config(
    page_title="Модель курьерской доставки",
    page_icon="🚚",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("🚚 Имитационная модель курьерской доставки")
st.write(
    "Модель исследует работу курьеров в пределах условной городской зоны: "
    "подготовку партий на складе, доставку в согласованные временные слоты, "
    "обслуживание клиентов и повторную загрузку."
)

st.sidebar.header("Навигация")
st.sidebar.page_link("pages/Main_model.py", label="Базовая модель")
st.sidebar.page_link("pages/Experiment_1.py", label="Эксперимент 1: число курьеров")
st.sidebar.page_link("pages/Experiment_2.py", label="Эксперимент 2: организация рейсов")

st.divider()
st.subheader("Структурная схема модели")
dot_string = """
digraph Delivery {
    rankdir=LR;
    node [shape=rectangle, style=filled, fillcolor=lightblue, fontname="Arial"];
    A [label="Подготовка\\nзаказов"];
    B [label="Формирование\\nпартии"];
    C [label="Маршрут\\nкурьера"];
    D [label="Визиты в\\nслоты"];
    E [label="Возврат на\\nсклад"];
    F [label="Следующая\\nпартия / конец смены"];
    A -> B -> C -> D -> E -> F;
    F -> B [label="после первого рейса, если есть время и заказы"];
}
"""
st.graphviz_chart(dot_string)

st.subheader("Состояния")
st.write(
    "Заказ: " + ", ".join(f"«{x}»" for x in mdl.ORDER_STATES) + ". "
    "Курьер: " + ", ".join(f"«{x}»" for x in mdl.COURIER_STATES) + "."
)
st.info(
    "Числа заказов, длительности и вероятности в учебной модели являются "
    "настраиваемыми допущениями, а не внутренними данными Lamoda."
)
