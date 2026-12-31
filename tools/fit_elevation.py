"""核对单次 FIT 中的逐点高程及分圈、活动爬升。只输出相对时间和统计。"""
import argparse
import json
from pathlib import Path

from tools.activity_fit import timed_records,read_activity


def height(record):
    # 增强海拔有值时优先使用。缺测不当作零，海平面和负高程仍保留。
    return record.altitude if record.enhanced_altitude is None else record.enhanced_altitude


def summary(records,windows,laps,session):
    """不跨暂停、缺测或长间隔累计。FIT 以 0.2 米为单位，先按整数求差。"""
    data=list(timed_records(records,windows))
    levels=[]
    win=up=down=seconds=pairs=0
    prev=None
    largest=None
    for i,r in enumerate(data):
        t=r.timestamp
        while t>windows[win][1]:
            win+=1
            prev=None
        h=height(r)
        if h is None:
            prev=None
            continue
        n=round(h*5)
        levels.append(n)
        if prev:
            a,b=prev
            dt=t-a
            unique=(i<2 or data[i-2].timestamp!=a) and (i+1==len(data) or data[i+1].timestamp!=t)
            if unique and 0<dt<=5000:
                pairs+=1
                seconds+=dt
                up+=max(0,n-b)
                down+=max(0,b-n)
                if largest is None or abs(n-b)>abs(largest['change_m']*5):
                    largest=dict(at_s=(a-windows[0][0])/1000,span_s=dt/1000,change_m=(n-b)/5)
        prev=(t,n)

    def total(key):
        values=[getattr(l,key) for l in laps]
        if not values or len(values)!=session.num_laps or None in values:
            return None
        return sum(values)

    return dict(samples=len(levels),missing=len(data)-len(levels),
                min_m=min(levels)/5 if levels else None,max_m=max(levels)/5 if levels else None,
                ascent_m=session.total_ascent,descent_m=session.total_descent,
                lap_ascent_m=total('total_ascent'),lap_descent_m=total('total_descent'),
                pairs=pairs,seconds=seconds/1000,up_m=up/5 if pairs else None,
                down_m=down/5 if pairs else None,largest=largest)


def inspect(path):
    _,messages,_,windows=read_activity(path,compact=True)
    return summary((m for m in messages if m.name=='record'),windows,
                   [m for m in messages if m.name=='lap'],next(m for m in messages if m.name=='session'))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('activities',type=Path,nargs='+')
    print(json.dumps([inspect(p) for p in parser.parse_args().activities],indent=2))
