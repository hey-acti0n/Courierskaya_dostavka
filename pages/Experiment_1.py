# -*- coding: utf-8 -*-
import pandas as pd
import streamlit as st

import courier_model as mdl


st.set_page_config(page_title="Эксперимент 1 — число курьеров", page_icon="🚚", layout="wide")
st.title("📊 Эксперимент 1: влияние числа курьеров")

with st.sidebar:
    st.header("Параметры эксперимента")
    st.page_link("start.py", label="[ Стартовая страница ]")
    min_couriers = st.slider("Минимум курьеров", 1, 12, 3)
    max_couriers = st.slider("Максимум курьеров", 1, 12, 8)
    replications = st.slider("Повторов на сценарий", 5, 100, 100, 5)
    demand_multiplier = st.slider("Множитель спроса", 0.5, 1.8, 1.0, 0.1)
    allow_reload = st.checkbox("Разрешить повторную загрузку", True)
    seed = st.number_input("Начальное значение seed", 0, 100000, 6000)
    run_btn = st.button("▶ Запустить эксперимент", type="primary")

if run_btn:
    if max_couriers < min_couriers:
        st.error("Максимум курьеров должен быть не меньше минимума.")
    else:
        results = []
        progress = st.progress(0.0)
        total = (max_couriers - min_couriers + 1) * replications
        completed = 0
        for courier_count in range(min_couriers, max_couriers + 1):
            config = {
                "num_couriers": courier_count,
                "demand_multiplier": demand_multiplier,
                "allow_reload": allow_reload,
            }
            for record in mdl.run_experiment(config, replications, seed=seed):
                record["couriers"] = courier_count
                results.append(record)
                completed += 1
                progress.progress(completed / total)

        frame = pd.DataFrame(results)
        grouped = frame.groupby("couriers").agg(
            timely_share=("on_time_share", "mean"),
            timely_all=("on_time_of_all", "mean"),
            uncompleted_share=("uncompleted_share", "mean"),
            late_visits=("late_visits", "sum"), lateness_sum=("lateness_sum", "sum"),
            utilization=("utilization", "mean"),
            mean_repeat_trips=("repeat_trips", "mean"),
        )
        grouped["avg_lateness"] = grouped.pop("lateness_sum") / grouped.late_visits.replace(0, float("nan"))
        st.subheader("Усредненные результаты")
        st.dataframe(
            grouped.style.format(na_rep="—", formatter=
                {
                    "timely_share": "{:.1%}",
                    "timely_all": "{:.1%}",
                    "uncompleted_share": "{:.1%}",
                    "avg_lateness": "{:.1f}",
                    "utilization": "{:.1%}",
                    "mean_repeat_trips": "{:.2f}",
                }
            ),
            width="stretch",
        )
        st.subheader("Доля заказов, выполненных в срок, от общего числа")
        st.line_chart(grouped["timely_all"].map(lambda value: value * 100))
        st.subheader("Средняя загрузка курьеров")
        st.line_chart(grouped["utilization"].map(lambda value: value * 100))
        st.caption(
            "Для всех уровней штата используются одинаковые начальные значения "
            "генератора; приведены средние по повторам."
        )
        with st.expander("Результаты отдельных прогонов"):
            st.dataframe(frame, width="stretch")
