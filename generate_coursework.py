"""Повторный расчёт всех таблиц и построение иллюстраций записки."""
from pathlib import Path
import csv
import statistics as st
from courier_model import run_experiment, run_model

OUT = Path(__file__).resolve().parent / 'coursework_appendix'
OUT.mkdir(exist_ok=True)
MODES = ['Одна загрузка','Две загрузки','Согласование','Спрос ×1,3']

def save(name, rows):
    with (OUT/name).open('w', encoding='utf-8-sig', newline='') as f:
        writer=csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

def interval(values):
    return st.mean(values), 1.984*st.stdev(values)/len(values)**.5

def summarize(rows):
    n=sum(r['late_visits'] for r in rows)
    result=dict(series=rows[0]['series'], couriers=rows[0]['num_couriers'],
                scenario=rows[0]['scenario'], late_count=n,
                delay_min=sum(r['lateness_sum'] for r in rows)/n if n else None)
    for k in rows[0]:
        if k not in ('series','scenario','seed','replication','num_couriers','avg_lateness'):
            result[k],result[k+'_ci95']=interval([r[k] for r in rows])
    return result

def calculate():
    days, stats, effects = [], [], []
    for k in range(3,9):
        cases=[('А', 1, 6000)]
        if k<=6:
            cases.extend(('Б–Г', i, 9000) for i in range(4))
        groups={}
        for series,i,seed in cases:
            cfg=dict(num_couriers=k,allow_reload=i!=0,optimize_route=i==2,
                     demand_multiplier=1.3 if i==3 else 1)
            rows=run_experiment(cfg,100,seed)
            for r in rows:
                r.update(series=series,scenario=MODES[i])
                assert r['repeat_trips']<=k
                assert r['total_units']==sum(r[f] for f in ('bought_units','returned_units','units_on_couriers','undelivered_on_couriers','units_at_depot'))
            groups[i]=rows
            days.extend(rows)
            stats.append(summarize(rows))
        if k<=6:
            for i,j in [(1,0),(2,1),(3,1)]:
                e=dict(couriers=k, comparison=MODES[i]+' − '+MODES[j])
                for f in ['on_time_share','on_time_of_all','uncompleted_share','distance_km','late_visits']:
                    e[f],e[f+'_ci95']=interval([a[f]-b[f] for a,b in zip(groups[i],groups[j])])
                effects.append(e)
    save('experiment_results.csv',days)
    save('summary.csv',stats)
    save('effects.csv',effects)
    for name,rows in zip(['orders','events','base','couriers'],run_model({'seed':42})):
        if name=='events':
            keys=dict.fromkeys(k for row in rows for k in row)
            rows=[keys|row for row in rows]
        save(name+'.csv',[rows] if name=='base' else rows)
    return stats

if __name__=='__main__':
    stats=calculate()
    from figures import draw
    draw(stats,OUT)
    print(f'{len(stats)*100} прогонов. Результаты в {OUT}')
