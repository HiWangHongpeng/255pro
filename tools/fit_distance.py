"""对相同记录区间核对 FIT 累计里程和相邻定位连线。只输出统计，不输出经纬度。"""
import argparse
from collections import Counter
import json
from pathlib import Path

from tools.activity_fit import distance_m, read_activity, timed_records


def aligned(records,windows):
    """只连接同一计时段内的相邻记录，不跨缺测、重复秒、里程回退或长间隔。"""
    rows=list(timed_records(records,windows))
    counts=Counter(r.timestamp for r in rows)
    pairs=duration=window=0
    gps=recorded=0.0
    skipped=Counter()
    for a,b in zip(rows,rows[1:]):
        while windows[window][1]<a.timestamp:
            window+=1
        dt=b.timestamp-a.timestamp
        if b.timestamp>windows[window][1]:
            skipped['pause']+=1
        elif counts[a.timestamp]!=1 or counts[b.timestamp]!=1:
            skipped['duplicate']+=1
        elif dt>5000:
            skipped['gap']+=1
        elif any(r.distance is None or r.position_lat is None or r.position_long is None for r in (a,b)):
            skipped['missing']+=1
        elif b.distance<a.distance:
            skipped['decrease']+=1
        else:
            left,right=((r.position_lat,r.position_long) for r in (a,b))
            if any(not (-90<=lat<=90 and -180<=lon<=180) for lat,lon in (left,right)):
                raise ValueError('坐标超出范围')
            pairs+=1
            duration+=dt
            gps+=distance_m(left,right)
            recorded+=b.distance-a.distance
    return dict(pairs=pairs,seconds=duration/1000,total_s=sum(b-a for a,b in windows)/1000,
                gps_m=round(gps,2) if pairs else None,fit_m=round(recorded,2) if pairs else None,
                skipped=dict(skipped))


def analyse(path):
    _,messages,_,windows=read_activity(path,compact=True)
    return aligned((m for m in messages if m.name=='record'),windows)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fit',type=Path,nargs='+')
    args=parser.parse_args()
    print(json.dumps([analyse(p) for p in args.fit],indent=2))
