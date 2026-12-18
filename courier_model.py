# -*- coding: utf-8 -*-
"""Дискретно-событийная модель работы службы курьерской доставки.

Реализует концептуальную модель из рубежной контрольной работы:
* состояния заказа и курьера (раздел 4), статус заказа независим от товарных единиц;
* диспетчер формирует партии с учётом слотов, адресов, вместимости и длительности смены;
* время переезда зависит от пары точек и времени суток (таблица 1);
* перед каждым визитом пересчитываются ожидаемые времена прибытия; изменение порядка
  требует звонков затронутым клиентам, при отказе выбирается другой допустимый вариант
  либо сохраняется прежний маршрут (разделы 2.2, 4, шаг 4 алгоритма);
* согласованное изменение создаёт новую версию маршрутного листа и при необходимости новое окно клиента (6.2);
* повторная загрузка разрешается только если успевают вернуться, загрузиться и обслужить
  хотя бы один ожидающий заказ до конца смены и его слота (раздел 4);
* невыкупленные товарные единицы возвращаются на склад вместе с курьером;
* к концу дня заказам без завершённого визита присваивается «не выполнен к концу дня».
"""

from dataclasses import dataclass
import math
import random

import simpy


DAY_MINUTES = 540
DEPOT = (0.0, 0.0)
CAPACITY = 8
EARLY_SLOT = (60.0, 300.0)    # 10:00–14:00
LATE_SLOT = (300.0, 540.0)    # 14:00–18:00

# Дорожная обстановка: множитель к «дорожной» части времени переезда (учебное допущение).
# Минуты от начала смены (0 = 09:00): утренний и вечерний часы пик.
TRAFFIC_PROFILE = ((0.0, 60.0, 1.20), (60.0, 450.0, 1.00), (450.0, 540.0, 1.25))
EXPECTED_NOISE = 2.0           # среднее U(-2; 6)
SERVICE_TRIANGLE = {True: (15.0, 30.0, 22.0), False: (5.0, 10.0, 7.0)}
MAX_WINDOW_SHIFT = 30.0        # на сколько минут клиент может согласиться сдвинуть конец слота
ROUTE_GAIN = 3.0               # минимальный выигрыш по времени для смены порядка
MAX_NEGOTIATIONS = 3           # сколько кандидатных маршрутов пробуем за один раз

# Состояния заказа
ST_READY = "готов на складе"
ST_ASSIGNED = "назначен курьеру"
ST_LOADED = "загружен"
ST_ENROUTE = "в пути"
ST_AT_CLIENT = "у клиента"
ST_BOUGHT = "выкуплен полностью"
ST_PARTIAL = "выкуплен частично"
ST_REFUSED = "отказ полностью"
ST_POSTPONED = "перенесен"
ST_UNFINISHED = "не выполнен к концу дня"
ORDER_STATES = (ST_READY, ST_ASSIGNED, ST_LOADED, ST_ENROUTE, ST_AT_CLIENT,
                ST_BOUGHT, ST_PARTIAL, ST_REFUSED, ST_POSTPONED, ST_UNFINISHED)
FINAL_STATES = (ST_BOUGHT, ST_PARTIAL, ST_REFUSED, ST_POSTPONED, ST_UNFINISHED)

# Состояния курьера
CS_TO_DEPOT = "едет на склад"
CS_LOADING = "получает партию"
CS_TO_CLIENT = "едет к клиенту"
CS_SERVING = "обслуживает клиента"
CS_NEGOTIATING = "согласует изменение маршрута"
CS_RETURNING = "возвращается на склад"
CS_DONE = "завершил смену"
CS_WAITING = "ожидает заказы на складе"
COURIER_STATES = (CS_TO_DEPOT, CS_LOADING, CS_TO_CLIENT, CS_SERVING, CS_NEGOTIATING,
                  CS_RETURNING, CS_DONE, CS_WAITING)

OUTCOME_TO_STATE = {
    "полный выкуп": ST_BOUGHT,
    "частичный выкуп": ST_PARTIAL,
    "полный отказ": ST_REFUSED,
    "клиент отсутствует": ST_POSTPONED,
}


@dataclass
class Order:
    order_id: int
    ready_at: float
    slot_start: float
    slot_end: float
    x: float
    y: float
    fitting: bool
    items: int = 3                         # товарные единицы в заказе
    status: str = ST_READY
    original_slot_start: float = 0.0
    original_slot_end: float = 0.0
    courier_id: int | None = None
    arrival_at: float | None = None
    service_at: float | None = None
    completed_at: float | None = None
    outcome: str | None = None
    bought_items: int = 0
    window_changed: bool = False

    def __post_init__(self):
        self.original_slot_start = self.slot_start
        self.original_slot_end = self.slot_end


@dataclass
class Courier:
    courier_id: int
    shift_start: float = 0.0
    shift_end: float = DAY_MINUTES
    state: str = CS_TO_DEPOT
    busy_minutes: float = 0.0              # работа: загрузка, путь, звонки, обслуживание
    wait_minutes: float = 0.0              # ожидание начала слота у клиента
    travel_minutes: float = 0.0
    service_minutes: float = 0.0
    loading_minutes: float = 0.0
    phone_minutes: float = 0.0
    distance_km: float = 0.0
    trips: int = 0
    returned_units: int = 0                # невыкупленные единицы на руках
    units_returned_total: int = 0          # возвращено на склад за день
    route_versions: int = 0                # число согласованных изменений маршрутных листов
    calls: int = 0
    refusals: int = 0


def _distance(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def traffic_factor(minute):
    for start, end, factor in TRAFFIC_PROFILE:
        if start <= minute < end:
            return factor
    return TRAFFIC_PROFILE[-1][2]


def _clamp_travel(base):
    return min(25.0, max(5.0, base))


def expected_travel_minutes(origin, destination, minute):
    """Ожидаемое время переезда (без случайной составляющей) для планирования."""
    distance = _distance(origin, destination)
    return _clamp_travel(5.0 + (distance * 1.3 + EXPECTED_NOISE) * traffic_factor(minute))


def _travel_minutes(rng, origin, destination, minute):
    """Случайное время переезда: зависит от пары точек и времени суток."""
    distance = _distance(origin, destination)
    noise = rng.uniform(-2.0, 6.0)
    minutes = _clamp_travel(5.0 + (distance * 1.3 + noise) * traffic_factor(minute))
    return minutes, distance


def expected_service_minutes(order):
    low, high, mode = SERVICE_TRIANGLE[order.fitting]
    return (low + high + mode) / 3.0


def _make_orders(rng, config):
    multiplier = float(config.get("demand_multiplier", 1.0))
    morning_count = int(config["morning_orders"]) if "morning_orders" in config else rng.randint(35, 55)
    additional_count = int(config["additional_orders"]) if "additional_orders" in config else rng.randint(0, 10)
    morning_count = max(0, round(morning_count * multiplier))
    additional_count = max(0, round(additional_count * multiplier))
    orders = []

    for order_id in range(1, morning_count + additional_count + 1):
        is_additional = order_id > morning_count
        if is_additional:
            ready_at = rng.uniform(180.0, 300.0)
            slot_start, slot_end = LATE_SLOT
        else:
            ready_at = 0.0
            slot_start, slot_end = (EARLY_SLOT if rng.random() < 0.6 else LATE_SLOT)
        orders.append(
            Order(
                order_id=order_id,
                ready_at=ready_at,
                slot_start=slot_start,
                slot_end=slot_end,
                x=rng.uniform(2.0, 8.0),
                y=rng.uniform(2.0, 8.0),
                fitting=rng.random() < 0.45,
                items=rng.randint(2, 5),
            )
        )
    return orders


# ---------------------------------------------------------------- планирование маршрута
def _baseline_route(batch):
    """Исходный порядок: по слотам, внутри слота — по расчётному времени движения от склада."""
    return sorted(
        batch,
        key=lambda o: (o.slot_end, expected_travel_minutes(DEPOT, (o.x, o.y), 0.0), o.order_id),
    )


def _nearest_chain(orders, origin):
    left, result, current = list(orders), [], origin
    while left:
        nxt = min(left, key=lambda o: (_distance(current, (o.x, o.y)), o.order_id))
        result.append(nxt)
        current = (nxt.x, nxt.y)
        left.remove(nxt)
    return result


def _candidate_routes(route, origin):
    """Кандидатные порядки визитов: ближайший сосед по всей партии и внутри слотов."""
    candidates = [_nearest_chain(route, origin)]
    grouped = []
    current = origin
    for slot_end in sorted({o.slot_end for o in route}):
        chain = _nearest_chain([o for o in route if o.slot_end == slot_end], current)
        grouped.extend(chain)
        if chain:
            current = (chain[-1].x, chain[-1].y)
    candidates.append(grouped)
    unique, seen = [], {tuple(o.order_id for o in route)}
    for cand in candidates:
        key = tuple(o.order_id for o in cand)
        if key not in seen:
            seen.add(key)
            unique.append(cand)
    return unique


def forecast_route(route, location, minute):
    """Ожидаемые прибытия и начала обслуживания по маршруту.
    Возвращает ([(order, arrival, start, end)], время окончания, длина пути)."""
    rows, current, now, path = [], location, minute, 0.0
    for order in route:
        point = (order.x, order.y)
        arrival = now + expected_travel_minutes(current, point, now)
        start = max(arrival, order.slot_start)
        end = start + expected_service_minutes(order)
        rows.append((order, arrival, start, end))
        path += _distance(current, point)
        current, now = point, end
    return rows, now, path


def _late_count(rows):
    return sum(1 for order, _, start, _ in rows if start > order.slot_end)


def run_model(config=None):
    """Один модельный рабочий день. Возвращает записи заказов, журнал событий,
    сводку показателей и записи курьеров."""
    config = dict(config or {})
    courier_count = int(config.get("num_couriers", 6))
    capacity = int(config.get("capacity", CAPACITY))
    horizon = float(config.get("sim_time", DAY_MINUTES))
    loading_duration = float(config.get("loading_minutes", 10.0))
    allow_reload = bool(config.get("allow_reload", True))
    optimize_route = bool(config.get("optimize_route", False))
    consent_probability = float(config.get("consent_probability", 0.75))
    seed = config.get("seed")

    if courier_count < 1:
        raise ValueError("num_couriers must be at least 1")
    if not 0 <= consent_probability <= 1:
        raise ValueError("Invalid consent probability")
    if capacity < 1 or capacity > CAPACITY:
        raise ValueError("capacity must be between 1 and 8")
    if not 0 < horizon <= DAY_MINUTES:
        raise ValueError("sim_time must be between 1 and 540 minutes")
    if loading_duration < 0:
        raise ValueError("loading_minutes cannot be negative")

    rng = random.Random(seed)
    orders = [o for o in _make_orders(rng, config) if o.ready_at <= horizon]
    env = simpy.Environment()
    couriers = [Courier(courier_id=i + 1, shift_end=horizon) for i in range(courier_count)]
    pending = list(orders)
    events = []

    def log(event, courier, order=None, batch_size=None, **details):
        events.append(
            {
                "time": env.now, **details,
                "event": event,
                "courier_id": courier.courier_id,
                "courier_state": courier.state,
                "order_id": order.order_id if order else None,
                "order_status": order.status if order else None,
                "batch_size": batch_size,
            }
        )

    # Моменты готовности известны заранее, выдача возможна только после ready_at.
    for o in orders:
        events.append(dict(time=o.ready_at, event="Готов на складе", order_id=o.order_id,
                               order_status=ST_READY, courier_id=None))

    # ---- формирование партии диспетчером: слоты, адреса, вместимость, смена
    def form_batch(available, depart_at):
        pool = sorted(available, key=lambda o: (o.slot_end, o.slot_start, o.order_id))
        batch, current = [], DEPOT
        while pool and len(batch) < capacity:
            nxt = min(pool, key=lambda o: (o.slot_end, _distance(current, (o.x, o.y)), o.order_id))
            pool.remove(nxt)
            route = _baseline_route(batch + [nxt])
            rows, end, _ = forecast_route(route, DEPOT, depart_at)
            if end <= horizon and not _late_count(rows):
                batch = route
                current = (nxt.x, nxt.y)
        return batch

    def negotiate(courier, remaining, location, refused):
        if len(remaining) < 2:
            return remaining
        initial, finish, _ = forecast_route(remaining, location, env.now)
        arrivals = {o.order_id: a for o, a, _, _ in initial}
        scored = []
        for cand in _candidate_routes(remaining, location):
            rows, end, _ = forecast_route(cand, location, env.now)
            if _late_count(rows) < _late_count(initial) or (
                    _late_count(rows) == _late_count(initial) and end <= finish - ROUTE_GAIN):
                scored.append((_late_count(rows), end, cand))
        for _, _, cand in sorted(scored, key=lambda v: v[:2])[:MAX_NEGOTIATIONS]:
            # Согласие на новый порядок в пределах окна с продлением до 30 мин.
            approved = set()
            while True:
                rows, end, _ = forecast_route(cand, location, env.now)
                affected = [o for o, a, _, _ in rows if abs(a - arrivals[o.order_id]) > 1e-8]
                if (end > horizon or any(b > o.original_slot_end + MAX_WINDOW_SHIFT
                                         for o, _, b, _ in rows)
                        or any(o.order_id in refused for o in affected)):
                    break
                todo = [o for o in affected if o.order_id not in approved]
                if not todo:
                    if not approved or any(b > o.slot_end and o.order_id not in approved
                                           for o, _, b, _ in rows):
                        break
                    for o, _, start, _ in rows:
                        if start > o.slot_end:
                            o.slot_end = min(start + 15, o.original_slot_end + MAX_WINDOW_SHIFT, horizon)
                            o.window_changed = True
                    courier.route_versions += 1
                    log("Новая версия маршрутного листа", courier,
                        route=route_ids(cand), version=courier.route_versions,
                        forecast_end=end, approvals=','.join(map(str, sorted(approved))),
                        windows=','.join(f"{o.order_id}={o.slot_end:.2f}" for o in cand))
                    return cand
                order = todo[0]
                call = rng.uniform(2, 5)
                if env.now + call >= horizon:
                    return remaining
                courier.state = CS_NEGOTIATING
                courier.calls += 1
                courier.phone_minutes += call
                courier.busy_minutes += call
                log("Звонок для согласования порядка визита", courier, order)
                yield env.timeout(call)
                if rng.random() >= consent_probability:
                    refused.add(order.order_id)
                    courier.refusals += 1
                    log("Клиент отказался менять порядок визита", courier, order)
                    break
                approved.add(order.order_id)
                log("Клиент согласился", courier, order)
        return remaining

    def route_ids(route):
        return ','.join(str(o.order_id) for o in route)

    def courier_process(courier):
        location = DEPOT
        log("Начало смены", courier)
        while env.now < horizon:
            courier.state = CS_TO_DEPOT
            available = [o for o in pending if o.ready_at <= env.now]
            batch = form_batch(available, env.now + loading_duration)
            if not batch:
                future = [o.ready_at for o in pending if env.now < o.ready_at < horizon]
                if not future:
                    break
                courier.state = CS_WAITING
                yield env.timeout(min(future) - env.now)
                continue
            for order in batch:
                pending.remove(order)
                order.status = ST_ASSIGNED
                order.courier_id = courier.courier_id

            courier.state = CS_LOADING
            courier.trips += 1
            courier.loading_minutes += loading_duration
            courier.busy_minutes += loading_duration
            log("Начало загрузки", courier, batch_size=len(batch))
            yield env.timeout(loading_duration)
            for order in batch:
                order.status = ST_LOADED
            rows, end, _ = forecast_route(batch, DEPOT, env.now)
            log("Выезд со склада", courier, batch_size=len(batch), route=route_ids(batch),
                forecast_end=end, planned_late=_late_count(rows), trip=courier.trips)

            route = _baseline_route(batch)
            refused = set()
            while route:
                if optimize_route:
                    route = yield from negotiate(courier, route, location, refused)
                order = route.pop(0)
                order.status = ST_ENROUTE
                courier.state = CS_TO_CLIENT
                travel, distance = _travel_minutes(rng, location, (order.x, order.y), env.now)
                if env.now + travel > horizon:
                    elapsed = horizon - env.now
                    courier.travel_minutes += elapsed
                    courier.busy_minutes += elapsed
                    courier.distance_km += distance * elapsed / travel
                    yield env.timeout(elapsed)
                    return
                courier.travel_minutes += travel
                courier.busy_minutes += travel
                courier.distance_km += distance
                yield env.timeout(travel)
                location = (order.x, order.y)
                order.arrival_at = env.now
                log("Прибытие к клиенту", courier, order)

                service_start = max(env.now, order.slot_start)
                if service_start >= horizon:
                    order.status = ST_READY
                    order.courier_id = None
                    pending.append(order)
                    continue
                courier.state = CS_SERVING
                if service_start > env.now:
                    wait = service_start - env.now
                    courier.wait_minutes += wait
                    yield env.timeout(wait)
                order.service_at = env.now
                order.status = ST_AT_CLIENT
                low, high, mode = SERVICE_TRIANGLE[order.fitting]
                service_duration = rng.triangular(low, high, mode)
                if env.now + service_duration > horizon:
                    elapsed = horizon - env.now
                    courier.service_minutes += elapsed
                    courier.busy_minutes += elapsed
                    yield env.timeout(elapsed)
                    log("Визит прерван в конце смены", courier, order)
                    return
                courier.service_minutes += service_duration
                courier.busy_minutes += service_duration
                yield env.timeout(service_duration)

                draw = rng.random()
                if draw < 0.55:
                    outcome, bought = "полный выкуп", order.items
                elif draw < 0.80:
                    outcome, bought = "частичный выкуп", rng.randint(1, order.items - 1)
                elif draw < 0.95:
                    outcome, bought = "полный отказ", 0
                else:
                    outcome, bought = "клиент отсутствует", 0
                order.outcome = outcome
                order.bought_items = bought
                order.completed_at = env.now
                order.status = OUTCOME_TO_STATE[outcome]
                courier.returned_units += order.items - bought
                log(outcome, courier, order)

            if env.now >= horizon:
                break

            can_reload = False
            if allow_reload and courier.trips == 1:
                ready = [o for o in pending if o.ready_at <= env.now]
                back = expected_travel_minutes(location, DEPOT, env.now)
                can_reload = bool(form_batch(ready, env.now + back + loading_duration))
            if location != DEPOT and (courier.returned_units > 0 or can_reload):
                courier.state = CS_RETURNING
                log("Возврат на склад", courier)
                travel, distance = _travel_minutes(rng, location, DEPOT, env.now)
                if env.now + travel > horizon:
                    courier.travel_minutes += horizon - env.now
                    courier.busy_minutes += horizon - env.now
                    courier.distance_km += distance * (horizon - env.now) / travel
                    yield env.timeout(horizon - env.now)
                    break
                courier.travel_minutes += travel
                courier.busy_minutes += travel
                courier.distance_km += distance
                yield env.timeout(travel)
                location = DEPOT
                courier.units_returned_total += courier.returned_units
                courier.returned_units = 0
                log("Прибытие на склад", courier)
            if not can_reload:
                break
        courier.state = CS_DONE
        log("Завершил смену", courier)

    for courier in couriers:
        env.process(courier_process(courier))
    # Обрабатываем также события ровно на границе смены.
    while env.peek() <= horizon:
        env.step()
    events.sort(key=lambda e: e["time"])

    # ---- закрытие дня: заказы без завершённого визита
    for order in orders:
        if order.completed_at is None:
            order.status = ST_UNFINISHED
    for courier in couriers:
        if courier.state != CS_DONE:
            courier.state = CS_DONE
            log("Завершил смену", courier)

    visited = [o for o in orders if o.completed_at is not None and o.outcome != "клиент отсутствует"]
    on_time = [o for o in visited if o.service_at <= o.slot_end]
    on_time_original = [o for o in visited if o.service_at <= o.original_slot_end]
    late = [o for o in visited if o.service_at > o.slot_end]
    lateness = [o.service_at - o.slot_end for o in late]
    total_orders = len(orders)
    completed_visits = len(visited)
    uncompleted = total_orders - completed_visits
    capacity_minutes = courier_count * horizon
    work = sum(c.busy_minutes for c in couriers)
    wait = sum(c.wait_minutes for c in couriers)
    distance_total = sum(c.distance_km for c in couriers)
    total_units = sum(o.items for o in orders)
    undelivered = sum(o.items for o in orders if o.completed_at is None and o.courier_id is not None)
    summary = {
        "undelivered_on_couriers": undelivered,
        "units_at_depot": sum(o.items for o in orders if o.courier_id is None),
        "lateness_sum": sum(lateness),
        "window_changes": sum(o.window_changed for o in orders),
        "num_couriers": courier_count,
        "total_orders": total_orders,
        "completed_visits": completed_visits,
        "on_time": len(on_time),
        "on_time_share": len(on_time) / completed_visits if completed_visits else 0.0,
        "on_time_share_original": len(on_time_original) / completed_visits if completed_visits else 0.0,
        "on_time_of_all": len(on_time) / total_orders if total_orders else 0.0,
        "uncompleted": uncompleted,
        "uncompleted_share": uncompleted / total_orders if total_orders else 0.0,
        "postponed": sum(1 for o in orders if o.status == ST_POSTPONED),
        "unfinished_end_of_day": sum(1 for o in orders if o.status == ST_UNFINISHED),
        "avg_lateness": sum(lateness) / len(lateness) if lateness else 0.0,
        "late_visits": len(late),
        "utilization": work / capacity_minutes if capacity_minutes else 0.0,
        "utilization_with_waiting": (work + wait) / capacity_minutes if capacity_minutes else 0.0,
        "waiting_minutes": wait,
        "travel_minutes": sum(c.travel_minutes for c in couriers),
        "trips": sum(c.trips for c in couriers),
        "repeat_trips": sum(max(0, c.trips - 1) for c in couriers),
        "distance_km": distance_total,
        "avg_distance_per_order": distance_total / completed_visits if completed_visits else 0.0,
        "phone_minutes": sum(c.phone_minutes for c in couriers),
        "calls": sum(c.calls for c in couriers),
        "call_refusals": sum(c.refusals for c in couriers),
        "route_changes": sum(c.route_versions for c in couriers),
        "total_units": total_units,
        "bought_units": sum(o.bought_items for o in orders),
        "returned_units": sum(c.units_returned_total for c in couriers),
        "units_on_couriers": sum(c.returned_units for c in couriers),
    }

    order_records = [
        {
            "order_id": o.order_id,
            "ready_at": o.ready_at,
            "slot_start": o.slot_start,
            "slot_end": o.slot_end,
            "original_slot_end": o.original_slot_end,
            "window_changed": o.window_changed,
            "fitting": o.fitting,
            "items": o.items,
            "bought_items": o.bought_items,
            "status": o.status,
            "courier_id": o.courier_id,
            "arrival_at": o.arrival_at,
            "service_at": o.service_at,
            "completed_at": o.completed_at,
            "outcome": o.outcome,
        }
        for o in orders
    ]
    courier_records = [
        {
            "courier_id": c.courier_id,
            "state": c.state,
            "shift_start": c.shift_start,
            "shift_end": c.shift_end,
            "trips": c.trips,
            "busy_minutes": c.busy_minutes,
            "wait_minutes": c.wait_minutes,
            "travel_minutes": c.travel_minutes,
            "service_minutes": c.service_minutes,
            "loading_minutes": c.loading_minutes,
            "phone_minutes": c.phone_minutes,
            "distance_km": c.distance_km,
            "route_versions": c.route_versions,
            "units_returned": c.units_returned_total,
            "return_load": c.returned_units,
        }
        for c in couriers
    ]
    return order_records, events, summary, courier_records


def run_experiment(config, replications=20, seed=42):
    """Повторяемые независимые прогоны одного сценария (одинаковые наборы seed для сравнения)."""
    if replications < 1:
        raise ValueError("replications must be at least 1")
    results = []
    for replication in range(replications):
        params = dict(config)
        params["seed"] = seed + replication
        _, _, summary, _ = run_model(params)
        summary["seed"] = params["seed"]
        summary["replication"] = replication + 1
        results.append(summary)
    return results


if __name__ == "__main__":
    _, _, result, _ = run_model({"seed": 42})
    print("Итог одного модельного дня")
    for key, value in result.items():
        print(f"{key}: {value}")
