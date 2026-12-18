# -*- coding: utf-8 -*-
import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

import courier_model as mdl


st.set_page_config(page_title="Курьерская доставка — базовая модель", page_icon="🚚", layout="wide")
st.title("🚚 Базовый прогон курьерской службы")

with st.sidebar:
    st.header("Параметры")
    st.page_link("start.py", label="[ Стартовая страница ]")
    num_couriers = st.slider("Число курьеров", 1, 12, 6)
    capacity = st.slider("Вместимость партии (заказов)", 1, 8, 8)
    allow_reload = st.checkbox("Разрешить повторную загрузку", True)
    optimize_route = st.checkbox("Пробовать изменить порядок визитов с согласованием", False)
    consent_probability = st.slider("Вероятность согласия клиента", 0.0, 1.0, 0.75, 0.05)
    demand_multiplier = st.slider("Множитель спроса", 0.5, 1.8, 1.0, 0.1)
    seed = st.number_input("Seed ГСЧ", 0, 100000, 42)
    run_btn = st.button("▶ Запуск модели", type="primary")

if run_btn:
    params = {
        "num_couriers": num_couriers,
        "capacity": capacity,
        "allow_reload": allow_reload,
        "optimize_route": optimize_route,
        "consent_probability": consent_probability,
        "demand_multiplier": demand_multiplier,
        "seed": int(seed),
    }
    with st.spinner("Выполняется моделирование одного рабочего дня..."):
        orders, events, summary, couriers = mdl.run_model(params)

    st.success("Моделирование завершено.")
    st.subheader("Итоговые показатели")
    columns = st.columns(4)
    columns[0].metric("Заказов в плане", summary["total_orders"])
    columns[1].metric(
        "Выполнено в слот",
        f"{summary['on_time_share'] * 100:.1f}%",
        help="Доля выполненных визитов, начатых не позднее окончания слота.",
    )
    columns[2].metric("Не выполнено / перенесено", summary["uncompleted"])
    columns[3].metric("Загрузка курьеров", f"{summary['utilization'] * 100:.1f}%")

    columns = st.columns(4)
    columns[0].metric("Среднее опоздание", f"{summary['avg_lateness']:.1f} мин" if summary["late_visits"] else "—")
    columns[1].metric("Рейсов", summary["trips"])
    columns[2].metric("Повторных рейсов", summary["repeat_trips"])
    columns[3].metric("Суммарный путь", f"{summary['distance_km']:.1f} км")

    columns = st.columns(4)
    columns[0].metric("Не выполнено к концу дня", summary["unfinished_end_of_day"])
    columns[1].metric("Перенесено (клиент отсутствует)", summary["postponed"])
    columns[2].metric("Возврат на склад, ед. товара", summary["returned_units"])
    columns[3].metric(
        "Согласованных изменений маршрута",
        summary["route_changes"],
        help=f"Звонков: {summary['calls']}, отказов клиентов: {summary['call_refusals']}.",
    )
    st.caption(
        f"Загрузка курьеров считается по работе (загрузка, путь, звонки, обслуживание): "
        f"{summary['utilization'] * 100:.1f}%. С учётом ожидания начала слота у клиента: "
        f"{summary['utilization_with_waiting'] * 100:.1f}%."
    )

    st.caption(f"К концу смены у курьеров осталось {summary['units_on_couriers']} ед. возврата и {summary['undelivered_on_couriers']} ед. в незавершённых заказах.")
    courier_frame = pd.DataFrame(couriers)
    st.subheader("Загрузка по курьерам")
    st.bar_chart(courier_frame.set_index("courier_id")[["busy_minutes", "wait_minutes"]])

    order_frame = pd.DataFrame(orders)
    st.subheader("Заказы по состояниям")
    state_counts = order_frame["status"].value_counts().reindex(mdl.ORDER_STATES).dropna().astype(int)
    st.bar_chart(state_counts)

    event_frame = pd.DataFrame(events)
    if not event_frame.empty:
        event_frame["time_from_start_h"] = event_frame["time"] / 60
        st.subheader("Хронология событий")
        fig, ax = plt.subplots(figsize=(10, 4))
        for courier_id, group in event_frame.groupby("courier_id"):
            ax.scatter(group["time_from_start_h"], [courier_id] * len(group), s=12, label=f"Курьер {courier_id}")
        ax.set_xlabel("Часы от начала смены")
        ax.set_ylabel("Курьер")
        ax.set_xlim(0, 9)
        ax.set_xticks(range(10))
        ax.grid(True, axis="x", alpha=0.3)
        ax.legend(ncol=3, fontsize=8)
        st.pyplot(fig)

    st.subheader("Журнал заказов")
    st.dataframe(order_frame, width="stretch")
    with st.expander("Курьеры (состояние, время работы, возвращённые товары)"):
        st.dataframe(courier_frame, width="stretch")
    with st.expander("Журнал событий"):
        st.dataframe(event_frame, width="stretch")
