"""用复核报告和原始帧生成可离线浏览的西山回放对照。"""
import argparse
from base64 import b64encode
from io import BytesIO
import json
from pathlib import Path

from tools.ahead_trial import screenshot
from tools.city_timing import BASELINE,read,verify


def positions(track):
    return {pts[0]:'有记录' for _,pts in track['fixes'] if len(pts)==1}


def panels(report,first):
    result=dict(first=dict(first['first_ms']),control=positions(report['control']))
    targets=set(first['missing'])
    for key in ('map','trace'):
        row=report[key]
        view=row['view']
        targets.update(view['hz4']['missing'])
        targets.update(view['hz20']['missing'])
        result[key]=dict(fit=positions(row),fast=dict(view['hz20']['first_ms']),
                         slow=dict(view['hz4']['first_ms']))
    trace=report['trace']['clock']
    fix,draw={},{}
    for sec,start,_,_,end in trace['events']:
        fix[sec]=fix.get(sec,0)+1
        if end is not None:
            draw.setdefault(sec,end-start)
    result['trace'].update(fix=fix,draw=draw)
    return result,sorted(targets)


def build(run,review,out):
    report=read(review/'report.json')
    verify(report)
    first=read(BASELINE/'report.json')['map']['screen']['delay']
    data,targets=panels(report,first)
    shots=read(review/'map-frames.json')
    source={}
    for _,_,frame in shots['times']:
        group=shots['shots'][frame][0]
        if len(group)==1:
            source.setdefault(group[0],frame)
    photos={}
    for sec in targets:
        if sec in source:
            pair=[sec,sec+1] if sec+1 in source else [sec-1,sec]
        else:
            pair=[max((n for n in source if n<sec),default=None),
                  min((n for n in source if n>sec),default=None)]
        photos[sec]=[]
        for t in pair:
            if t not in source:
                continue
            frame=screenshot(run,'map',source[t])
            buf=BytesIO()
            frame.save(buf,format='PNG')
            photos[sec].append([f'全市版 · 输入第 {t} 秒',
                                'data:image/png;base64,'+b64encode(buf.getvalue()).decode()])
    data['photos']=photos
    template=Path(__file__).with_name('city_timing.html').read_text()
    out.write_text(template.replace('/*DATA*/',json.dumps(data,ensure_ascii=False)),encoding='utf-8')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('run','review','out'):
        p.add_argument(key,type=Path)
    build(**vars(p.parse_args()))
