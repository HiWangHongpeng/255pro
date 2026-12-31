"""按 1.0 验收标准计算同一设备的有无字段耗电差，仅分析记录表，不推算续航。"""
import argparse
import csv
import json
import math
from pathlib import Path

COLUMNS = ('run_id','device','firmware','settings','route','mode','timer_s','map_s',
           'start_pct','end_pct','distance_km','temperature_c','weather')


def analyze(rows):
    if not rows:
        raise ValueError('没有实测记录')
    seen = set()
    profiles = set()
    routes = set()
    short = {'stock':[],'field':[]}
    order = []
    long_runs = []
    for row in rows:
        if not all((row.get(key) or '').strip() for key in COLUMNS):
            raise ValueError('记录有缺项')
        rid = row['run_id']
        if rid in seen:
            raise ValueError('活动编号重复')
        seen.add(rid)
        profiles.add((row['device'],row['firmware'],row['settings']))
        mode = row['mode']
        duration,visible,start,end,km,temp = (float(row[key]) for key in COLUMNS[6:12])
        if not all(math.isfinite(x) for x in (duration,visible,start,end,km,temp)):
            raise ValueError('记录含非有限数值')
        if not (0<=visible<=duration and 0<=end<=start<=100 and km>0 and duration>0):
            raise ValueError('时长、距离或电量数据异常')
        if mode=='long':
            long_runs.append(dict(run_id=rid,full_start=start==100,timer_10h=duration>=36000,
                                  route_50km=km>=50,map_fraction=visible/duration,
                                  visible_80pct=visible>=.8*duration,end_20pct=end>=20))
        elif mode in short:
            if duration<3600 or (mode=='stock' and visible!=0) or (mode=='field' and visible==0):
                raise ValueError('短测需要至少一小时并且页面时长应与模式相符')
            routes.add(row['route'])
            order.append(mode)
            short[mode].append((start-end,duration))
        else:
            raise ValueError('模式应为 stock、field 或 long')
    if len(profiles)!=1 or len(routes)>1:
        raise ValueError('需使用同一设备、固件和设置，短测使用同一路线')
    result = {'long_runs':long_runs,'short_order':order,'extra_pph':None}
    if min(map(len,short.values()))>=2:
        for mode,group in short.items():
            result[mode+'_pph'] = 3600*sum(a for a,b in group)/sum(b for a,b in group)
        extra = result['field_pph']-result['stock_pph']
        result.update(extra_pph=extra,within_1_5=extra<=1.5,
                      reversed_pairs=any(order[i:i+2]==['stock','field'] for i in range(0,len(order),2))
                      and any(order[i:i+2]==['field','stock'] for i in range(0,len(order),2)))
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file',type=Path)
    args = parser.parse_args()
    with args.file.open(encoding='utf-8-sig',newline='') as src:
        try:
            print(json.dumps(analyze(list(csv.DictReader(src))),indent=2,ensure_ascii=False))
        except ValueError as exc:
            parser.exit(1,f'无法统计，{exc}\\n')
