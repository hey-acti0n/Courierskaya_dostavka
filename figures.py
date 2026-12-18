"""Схемы и графики записки, рисунки 1–7."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
from matplotlib.patches import Rectangle

def draw(stats,out):
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10})
    def begin(h=4.5):
        nonlocal ax,fig
        fig=plt.figure(figsize=(10,h))
        ax=fig.add_axes([0,0,1,1],xlim=(0,10),ylim=(0,h))
        ax.axis('off')
    def box(x,y,label,w=1.8,h=.66,fc='#e8f1f8',size=10):
        ax.add_patch(Rectangle((x-w/2,y-h/2),w,h,facecolor=fc,edgecolor='#284b63',lw=1.35))
        ax.text(x,y,label,ha='center',va='center',fontsize=size)
    def arrow(*points):
        x,y=zip(*points)
        ax.plot(x,y,color='#263f51',lw=1.15)
        ax.annotate('',points[-1],points[-2],arrowprops=dict(arrowstyle='->',color='#263f51',lw=1.2,shrinkB=0))
    def txt(x,y,t):
        ax.text(x,y,t,ha='center',va='center',fontsize=9)
    def save(name):
        fig.savefig(out/(name+'.png'),dpi=220,facecolor='white')
        plt.close(fig)
    fig=ax=None
    begin(3.2)
    for i,t in enumerate(['Готовность\nзаказов','Склад и\nдиспетчер','Маршрут\nи звонки','Переезд\nи визит','Выкуп\nи возврат']):
        box(1+i*2,2.4,t,1.56,.86, size=10)
        if i:arrow((i*2-.22,2.4),(i*2+.22,2.4))
    arrow((9,1.97),(9,1.25),(3,1.25),(3,1.97))
    txt(6,1.54,'Возврат на склад для второго рейса')
    txt(5,.64,'Диспетчер проверяет готовность заказов, вместимость партии, слоты и конец смены.')
    txt(5,.31,'У каждого курьера не более двух рейсов за день.')
    save('system_structure')
    begin(4.7)
    for i,t in enumerate(['Склад\nочередь заказов','Курьер\nсмена, груз','Маршрутный лист\nверсия, порядок','Визит\nприбытие, исход','Заказ\nслот, адрес','Клиент\nсогласие, явка']):
        x=[1.25,5,8.75,8.75,5,1.25][i]
        box(x,4 if i<3 else 2.45,t,2.35,.93,size=11)
    for y,labels in [(4,['1 снабжает *','1    ведёт    *']),(2.45,['1   делает   *','1 → 0..1'])]:
        for i in range(2):
            x=2.425+i*3.75
            arrow((x,y),(x+1.4,y))
            txt(x+.7,y+.18,labels[i])
    arrow((8.75,3.535),(8.75,2.915))
    txt(7.72,3.22,'1 содержит *')
    box(5,.69,'Товарная единица\nвыкуп или возврат',2.55,.93,size=11)
    arrow((5,1.985),(5,1.155))
    txt(6.11,1.57,'1 включает 2–5')
    save('class_diagram')
    begin()
    for i,t in enumerate(['Готов\nна складе','Назначен\nкурьеру','Загружен','В пути','У клиента']):
        box(1+2*i,3.96,t,1.56,.76)
        if i:arrow((i*2-.22,3.96),(i*2+.22,3.96))
        arrow((1+2*i,3.58),(1+2*i,2.88))
    ax.plot([1,9],[2.88,2.88],color='#263f51',lw=1.1)
    arrow((1,2.88),(1,1.02))
    txt(4.1,2.61,'18:00, визит не завершён')
    box(1,.62,'Не выполнен\nк концу дня',1.8,.8,'#f8e1de')
    arrow((9.78,3.96),(9.93,3.96),(9.93,1.8),(9,1.8))
    txt(7.85,2.04,'Визит завершён')
    ax.plot([3,9],[1.8,1.8],color='#263f51',lw=1.1)
    for i,t in enumerate(['Полный\nвыкуп','Частичный\nвыкуп','Полный\nотказ','Перенос']):
        x=3+2*i
        arrow((x,1.8),(x,1.02))
        box(x,.62,t,1.76,.8,'#f6edd8')
    save('order_states')
    begin()
    for x,y,t in [(1.2,3.9,'На складе'),(4.9,3.9,'Получает партию'),(8.7,3.9,'Согласует порядок'),(8.7,2.2,'Едет к клиенту'),(4.9,2.2,'Обслуживает'),(1.2,2.2,'Возвращается'),(1.2,.53,'Ожидает заказы'),(4.9,.53,'Завершил смену')]:
        box(x,y,t,2.22,.7,'#f6edd8' if x==4.9 and y<1 else '#e8f1f8')
    arrow((2.31,3.9),(3.79,3.9))
    arrow((6.01,3.9),(7.59,3.9))
    arrow((8.7,3.55),(8.7,2.55))
    arrow((6.01,3.65),(6.42,3.65),(6.42,2.99),(8.2,2.99),(8.2,2.55))
    arrow((7.59,2.2),(6.01,2.2))
    arrow((5.38,2.55),(5.38,2.99),(6.75,2.99))
    arrow((6.75,2.99),(6.75,3.9))
    txt(5.83,3.18,'ещё визит')
    arrow((3.79,2.2),(2.31,2.2))
    arrow((1.2,2.55),(1.2,3.55))
    txt(2.23,3.07,'второй рейс')
    arrow((1.2,1.85),(1.2,.88))
    arrow((2.31,.53),(3.79,.53))
    arrow((4.9,1.85),(4.9,.88))
    arrow((1.63,1.85),(1.63,1.46),(4.9,1.46))
    arrow((2.15,.88),(2.15,1.21),(3.04,1.21),(3.04,3.9))
    txt(7.63,1.3,'В 18:00 смена завершается')
    txt(7.63,1,'из любого рабочего состояния.')
    save('courier_states')
    begin(8.9)
    for i,t in enumerate(['Начало смены и генерация заказов','Выбор готовых заказов с проверкой слотов и смены','Загрузка партии и выезд со склада','Прогноз прибытия, звонки и проверка нового порядка','Переезд, ожидание слота, обслуживание и учёт возврата','В партии остались адреса?','Первый рейс завершён и второй возможен?','Возврат груза при необходимости и завершение смены','Закрытие дня и расчёт показателей']):
        y=8.4-i*.98
        box(5,y,t,6.6,.67,'#fff2cd' if i in (5,6) else '#e8f1f8',11)
        if i:arrow((5,y+.645),(5,y+.335))
        if i in (5,6):txt(5.34,y-.49,'нет')
    arrow((8.3,3.5),(9.3,3.5),(9.3,5.46),(8.3,5.46))
    txt(8.8,3.7,'да')
    arrow((1.7,2.52),(.75,2.52),(.75,7.42),(1.7,7.42))
    txt(1.22,2.76,'да')
    ax.text(.5,4.92,'Возврат на склад',rotation=90,ha='center',va='center')
    save('model_algorithm')
    A=[r for r in stats if r['series']=='А']
    B=[r for r in stats if r['series']!='А' and r['couriers']==6]
    def style(ax):
        ax.grid(axis='y',alpha=.3)
        ax.set_axisbelow(True)
        ax.set_ylabel('Доля, %')
        ax.yaxis.set_major_formatter(FuncFormatter(lambda x,pos:f'{x:g}'.replace('.',',')))
    fig,axes=plt.subplots(2,1,figsize=(9,5.1),height_ratios=[1.45,1],sharex=True,layout='constrained')
    for ax,k,label,marker,color in [(axes[0],'on_time_share','В срок среди завершённых','^','#ed821d'),(axes[0],'on_time_of_all','В срок от всех заказов','o','#2678b7'),(axes[1],'uncompleted_share','Не выполнено, включая переносы','s','#368a47')]:
        ax.errorbar(range(3,9),[r[k]*100 for r in A],yerr=[r[k+'_ci95']*100 for r in A],fmt=marker+'-',color=color,capsize=4,label=label)
        style(ax)
    axes[0].axhline(95,color='gray',linestyle='--',label='Ориентир 95 %')
    axes[0].set_ylim(83,102)
    axes[0].legend(loc='lower right',fontsize=9)
    axes[1].set_ylim(0,17)
    axes[1].set_xlabel('Число курьеров')
    axes[1].legend()
    save('courier_count_results')
    fig,ax=plt.subplots(figsize=(9,4.45),layout='constrained')
    style(ax)
    for k,d,c,t in [('on_time_of_all',-.19,'#2678b7','В срок от всех заказов'),('uncompleted_share',.19,'#ed821d','Не выполнено, включая переносы')]:
        v=[r[k]*100 for r in B]
        bars=ax.bar([i+d for i in range(4)],v,.38,color=c,label=t,yerr=[r[k+'_ci95']*100 for r in B],capsize=3)
        ax.bar_label(bars,labels=[f'{x:.2f}'.replace('.',',') for x in v],padding=4)
    ax.set_xticks(range(4),['Один рейс','До двух рейсов','До двух рейсов\nи согласование','До двух рейсов\nи спрос ×1,3'])
    ax.legend(loc='upper center',ncol=2)
    ax.set_ylim(0,118)
    save('trip_scenarios')
