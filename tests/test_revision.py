import unittest
from unittest.mock import patch
import courier_model as model
from generate_coursework import summarize


class RevisionTests(unittest.TestCase):
    def test_limit_and_feasibility(self):
        for seed in range(40):
            orders, events, summary, couriers = model.run_model(dict(seed=seed, num_couriers=3))
            self.assertTrue(all(c['trips'] <= 2 for c in couriers))
            self.assertEqual(summary['repeat_trips'],sum(c['trips']==2 for c in couriers))
            for e in events:
                if e['event']=='Выезд со склада':
                    self.assertLessEqual(e['forecast_end'],540)
                    self.assertEqual(e['planned_late'],0)
                    for i in e['route'].split(','):
                        self.assertLessEqual(orders[int(i)-1]['ready_at'],e['time']-10+1e-8)

    def test_contacts_and_window(self):
        changes=0
        for seed in [40,*range(9000,9100)]:
            orders,events,s,c=model.run_model(dict(seed=seed,num_couriers=3,optimize_route=True))
            changes+=s['window_changes']
            self.assertTrue(all(o['slot_end']<=min(540,o['original_slot_end']+30) for o in orders))
            self.assertEqual(len(orders),sum(x['event']=='Готов на складе' for x in events))
            self.assertEqual(s['calls'],s['call_refusals']+sum(x['event']=='Клиент согласился' for x in events))
            for x in events:
                if x['event']=='Новая версия маршрутного листа':
                    self.assertTrue(x['approvals'])
                    self.assertLessEqual(x['forecast_end'],540)
        self.assertGreater(changes,0)

    def test_new_forecast_after_call(self):
        observed=[]
        original=model.forecast_route
        def trace(route,point,minute):
            observed.append(minute)
            return original(route,point,minute)
        with patch.object(model,'forecast_route',trace):
            events=model.run_model(dict(seed=40,num_couriers=3,optimize_route=True,consent_probability=1))[1]
        answers=[e['time'] for e in events if e['event']=='Клиент согласился']
        self.assertTrue(answers)
        self.assertTrue(all(t in observed for t in answers))

    def test_service_cutoff(self):
        orders,events,s,couriers=model.run_model(dict(seed=6104,num_couriers=3))
        pending=[o for o in orders if o['service_at'] and not o['completed_at']]
        self.assertTrue(pending)
        for o in pending:
            c=couriers[o['courier_id']-1]
            done=sum(x['completed_at']-x['service_at'] for x in orders if x['completed_at'] and x['courier_id']==o['courier_id'])
            self.assertAlmostEqual(c['service_minutes'],done+540-o['service_at'])

    def test_return_fraction(self):
        with patch.object(model,'_travel_minutes',side_effect=[(10,4),(20,4)]), patch.object(model.random.Random,'triangular',return_value=8), patch.object(model,'_make_orders',return_value=[model.Order(1,0,60,300,2,2,False)]), patch.object(model.random.Random,'random',return_value=.9):
            s=model.run_model(dict(num_couriers=1,sim_time=78))[2]
        self.assertAlmostEqual(s['distance_km'],6)
        self.assertEqual(s['units_on_couriers'],3)
        self.assertEqual(s['returned_units'],0)

    def test_late_visits_are_weighted(self):
        rows=[dict(series='A',scenario='test',num_couriers=3,late_visits=n,lateness_sum=t) for n,t in [(0,0),(2,40),(1,5)]]
        self.assertEqual(summarize(rows)['delay_min'],15)
        self.assertIsNone(summarize([rows[0],rows[0]])['delay_min'])
