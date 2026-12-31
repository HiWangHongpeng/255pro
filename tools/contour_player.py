"""按同一模拟输入位置并排查看西山 40 米和 20 米等高线实测画面。"""
import argparse
import json
from pathlib import Path

from bundle import PROJECT
from tools.combined_player import capture


def pairs(a,b):
    if (a['playback']!=b['playback'] or a['route']!=b['route']
            or [r['base']['interval_m'] for r in (a,b)]!=[40,20]):
        raise ValueError('需要相同 GPX 及输入位置的 40 米与 20 米记录')
    tables=[]
    for row in (a,b):
        delay=row['map']['screen']['delay']
        table=dict(delay['first_ms'])
        if len(table)!=delay['matched'] or any(t<s*1000 for s,t in table.items()):
            raise ValueError('画面首次匹配的时间有误')
        tables.append(table)
    common=sorted(tables[0].keys()&tables[1].keys())
    if not common:
        raise ValueError('没有可逐点比较的画面')
    return [(sec,tables[0][sec],tables[1][sec]) for sec in common]


def collect(folder,path,stats,targets):
    run=capture(folder,path.name,records=path.parent)
    index={ms:(i,state,ram) for ms,i,state,ram in run['index']}
    frames=[]
    for sec,stamp in targets:
        i,state,ram=index[stamp]
        frames.append([run['images'][i],stamp-sec*1000,state,ram])
    return dict(frames=frames,kb=stats['map']['memory']['max_displayed_kB'],
                p95=stats['map']['screen']['delay']['p95_ms'],
                eligible=stats['map']['screen']['delay']['eligible'])


def render(old,new,output):
    base=PROJECT/'docs/measurements/beijing'
    saved=[base/'combined/xishan',base/'relief/combined']
    stats=[json.loads((d/'report.json').read_text()) for d in saved]
    plan=pairs(*stats)
    results=[]
    for i,(folder,path) in enumerate(zip((old,new),saved)):
        results.append(collect(folder,path,stats[i],[(r[0],r[1+i]) for r in plan]))
    data=dict(seconds=[r[0] for r in plan],results=results)
    html=Path(__file__).with_suffix('.html').read_text()
    output.write_text(html.replace('/*RESULTS*/{}',json.dumps(data,separators=(',',':')).replace('<',r'\u003c')),encoding='utf-8')
    print(len(plan),'个共同位置')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('old','new','output'):
        p.add_argument(key,type=Path)
    render(**vars(p.parse_args()))
