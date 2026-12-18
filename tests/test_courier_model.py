import unittest

import courier_model


class CourierModelTests(unittest.TestCase):
    def test_seed_reproduces_orders_and_indicators(self):
        config = {
            "seed": 123,
            "num_couriers": 5,
            "morning_orders": 24,
            "additional_orders": 4,
        }
        first = courier_model.run_model(config)
        second = courier_model.run_model(config)

        self.assertEqual(first[0], second[0])
        self.assertEqual(first[2], second[2])

    def test_all_orders_are_accounted_for_and_capacity_is_respected(self):
        orders, events, summary, couriers = courier_model.run_model(
            {
                "seed": 12,
                "num_couriers": 3,
                "capacity": 4,
                "morning_orders": 23,
                "additional_orders": 5,
            }
        )

        self.assertEqual(len(orders), summary["total_orders"])
        self.assertEqual(
            summary["total_orders"],
            summary["completed_visits"] + summary["uncompleted"],
        )
        self.assertTrue(all(courier["trips"] >= 0 for courier in couriers))
        loads = [event for event in events if event["event"] == "Начало загрузки"]
        self.assertTrue(all(event["batch_size"] <= 4 for event in loads))
        self.assertTrue(all(0 <= summary[key] <= 1 for key in ("on_time_share", "uncompleted_share", "utilization")))

    def test_disabling_reload_limits_each_courier_to_one_trip(self):
        _, _, _, couriers = courier_model.run_model(
            {
                "seed": 44,
                "num_couriers": 4,
                "capacity": 2,
                "morning_orders": 30,
                "additional_orders": 0,
                "allow_reload": False,
            }
        )

        self.assertTrue(all(courier["trips"] <= 1 for courier in couriers))

    def test_every_order_ends_in_a_declared_final_state(self):
        orders, _, summary, couriers = courier_model.run_model({"seed": 7, "num_couriers": 4})
        self.assertTrue(all(o["status"] in courier_model.FINAL_STATES for o in orders))
        self.assertEqual(
            summary["unfinished_end_of_day"] + summary["postponed"]
            + sum(o["status"] in (courier_model.ST_BOUGHT, courier_model.ST_PARTIAL, courier_model.ST_REFUSED) for o in orders),
            summary["total_orders"],
        )
        self.assertTrue(all(c["state"] == courier_model.CS_DONE for c in couriers))

    def test_unbought_units_are_returned_to_depot(self):
        orders, _, summary, _ = courier_model.run_model({"seed": 21, "num_couriers": 5})
        expected = sum(
            o["items"] - o["bought_items"] for o in orders if o["completed_at"] is not None
        )
        self.assertEqual(summary["returned_units"] + summary["units_on_couriers"], expected)
        partial = [o for o in orders if o["outcome"] == "частичный выкуп"]
        self.assertTrue(all(0 < o["bought_items"] < o["items"] for o in partial))

    def test_travel_time_depends_on_time_of_day(self):
        far = (8.0, 8.0)
        rush = courier_model.expected_travel_minutes(courier_model.DEPOT, far, 10.0)
        calm = courier_model.expected_travel_minutes(courier_model.DEPOT, far, 200.0)
        self.assertGreater(rush, calm)
        for minute in (0.0, 100.0, 500.0):
            value = courier_model.expected_travel_minutes(courier_model.DEPOT, far, minute)
            self.assertTrue(5.0 <= value <= 25.0)

    def test_no_courier_starts_a_trip_that_cannot_finish_in_shift(self):
        orders, events, _, couriers = courier_model.run_model({"seed": 5, "num_couriers": 2, "morning_orders": 50})
        horizon = courier_model.DAY_MINUTES
        self.assertTrue(all(o["completed_at"] is None or o["completed_at"] <= horizon for o in orders))
        self.assertTrue(all(c["busy_minutes"] + c["wait_minutes"] <= horizon + 1e-6 for c in couriers))

    def test_route_change_needs_calls_and_creates_new_version(self):
        total_changes = total_calls = 0
        for seed in range(40):
            _, events, summary, couriers = courier_model.run_model(
                {"seed": seed, "num_couriers": 3, "optimize_route": True, "consent_probability": 1.0}
            )
            total_changes += summary["route_changes"]
            total_calls += summary["calls"]
            self.assertEqual(summary["call_refusals"], 0)
            self.assertEqual(summary["route_changes"], sum(c["route_versions"] for c in couriers))
        self.assertGreater(total_calls, 0)
        self.assertGreater(total_changes, 0)

    def test_refusal_keeps_original_commitments(self):
        orders, _, summary, _ = courier_model.run_model(
            {"seed": 9, "num_couriers": 3, "optimize_route": True, "consent_probability": 0.0}
        )
        self.assertEqual(summary["route_changes"], 0)
        self.assertFalse(any(o["window_changed"] for o in orders))

    def test_without_route_changes_there_are_no_calls(self):
        _, _, summary, _ = courier_model.run_model({"seed": 9, "num_couriers": 3})
        self.assertEqual(summary["calls"], 0)

    def test_utilization_excludes_waiting_for_slot_start(self):
        _, _, summary, couriers = courier_model.run_model({"seed": 3, "num_couriers": 6})
        work = sum(c["loading_minutes"] + c["travel_minutes"] + c["phone_minutes"] + c["service_minutes"] for c in couriers)
        self.assertAlmostEqual(summary["utilization"], work / (6 * courier_model.DAY_MINUTES), places=6)
        self.assertGreaterEqual(summary["utilization_with_waiting"], summary["utilization"])

    def test_invalid_capacity_is_rejected(self):
        with self.assertRaises(ValueError):
            courier_model.run_model({"capacity": 0})


if __name__ == "__main__":
    unittest.main()
