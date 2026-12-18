# -*- coding: utf-8 -*-
import pandas as pd
import streamlit as st

import courier_model as mdl


st.set_page_config(page_title="Эксперимент 2 — организация рейсов", page_icon="🚚", layout="wide")
st.title("📊 Эксперимент 2: повторные рейсы и маршрут")

with st.sidebar:
    st.header("Параметры эксперимента")
    st.page_link("start.py", label="[ Стартовая страница ]")
    num_couriers = st.slider("Число курьеров", 1, 12, 6)
    replications = st.slider("Повторов на сценарий", 5, 100, 100, 5)
    demand_multiplier = st.slider("Множитель спроса", 0.5, 1.8, 1.0, 0.1)
    seed = st.number_input("Начальное значение seed", 0, 100000, 9000)
    run_btn = st.button("▶ Сравнить сценарии", type="primary")

if run_btn:
    scenarios = [
        ("Одна загрузка, исходный маршрут", False, False),
        ("Повторная загрузка", True, False),
        ("Повторная загрузка и согласуемая перестановка", True, True),
        ("Повышенный спрос (×1,3)", True, False),
    ]
    results = []
    progress = st.progress(0.0)
    total = len(scenarios) * replications
    completed = 0

    for label, allow_reload, optimize_route in scenarios:
        config = {
            "num_couriers": num_couriers,
            "demand_multiplier": round(demand_multiplier * 1.3, 5) if label.startswith("Повыш") else demand_multiplier,
            "allow_reload": allow_reload,
            "optimize_route": optimize_route,
        }
        for record in mdl.run_experiment(config, replications, seed=seed):
            record["scenario"] = label
            results.append(record)
            completed += 1
            progress.progress(completed / total)

    frame = pd.DataFrame(results)
    grouped = frame.groupby("scenario").agg(
        timely_share=("on_time_share", "mean"),
        on_time_of_all=("on_time_of_all", "mean"),
        uncompleted_share=("uncompleted_share", "mean"),
        late_visits=("late_visits", "sum"), lateness_sum=("lateness_sum", "sum"),
        utilization=("utilization", "mean"),
        repeat_trips=("repeat_trips", "mean"),
        distance_km=("distance_km", "mean"),
    )
    grouped["avg_lateness"] = grouped.pop("lateness_sum") / grouped.late_visits.replace(0, float("nan"))
    st.subheader("Сравнение сценариев")
    st.dataframe(
        grouped.style.format(na_rep="—", formatter=
            {
                "timely_share": "{:.1%}",
                "on_time_of_all": "{:.1%}",
                "uncompleted_share": "{:.1%}",
                "avg_lateness": "{:.1f}",
                "utilization": "{:.1%}",
                "repeat_trips": "{:.2f}",
                "distance_km": "{:.1f}",
            }
        ),
        width="stretch",
    )
    st.subheader("Своевременность и невыполненные заказы")
    chart = grouped[["on_time_of_all", "uncompleted_share"]].rename(
        columns={
            "on_time_of_all": "Выполнено в срок от всех заказов",
            "uncompleted_share": "Не выполнено / перенесено",
        }
    ) * 100
    st.bar_chart(chart)
    st.caption(
        "Для изменения порядка требуется согласие затронутых клиентов. "
        "По каждому измененному визиту моделируется звонок, затраты времени и "
        "вероятность согласия клиента."
    )
    with st.expander("Результаты отдельных прогонов"):
        st.dataframe(frame, width="stretch")
