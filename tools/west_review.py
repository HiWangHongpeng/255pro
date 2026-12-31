"""复核西山两段实时时钟回放。只用有唯一底图位置的样本估计显示时差。"""
import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from bundle import digest
from maps import tracks
from tools.ahead_trial import read_schedule,screenshot
from tools.beijing import Grid
from tools.beijing_resources import check as check_base
from tools.beijing_trial import simulated_pixel
from tools.combined_build import compatible,coverage
from tools.combined_review import activity,long_gaps,screen
from tools.field_memory import measure
from tools.fit_elevation import inspect as elevation
from tools.pulse_trial import templates,label
from tools.sim_elevation import with_heights
from tools.west_trial import PLAN,SECONDS,START,programs,trajectory

SLOTS=('control','map','small')


def timeline(rows,keys):
    first={}
    order=[]
    for _,ms,candidates,*_ in rows:
        if len(candidates)==1:
            sec=candidates[0]
            first.setdefault(sec,ms)
            if not order or order[-1]!=sec:
                order.append(sec)
    eligible=[i for i in range(4,SECONDS-2) if keys.count(keys[i])==1]
    samples=[first[i]-1000*i for i in eligible if i in first]
    missing=[i for i in eligible if i not in first]
    # 将未出现的输入排到末尾。缺样超过 5% 时不报全体 P95。
    rank=(len(eligible)*95+99)//100
    return dict(eligible=len(eligible),matched=len(samples),missing=missing,
                first_ms=[[i,first[i]] for i in eligible if i in first],
                backwards=[[a,b] for a,b in zip(order,order[1:]) if a>b],
                p95_ms=sorted(samples)[rank-1] if 0<rank<=len(samples) else None,
                min_ms=min(samples,default=None),max_ms=max(samples,default=None))


def small_view(run,stamps,out):
    masks=templates()
    rows=[]
    for i,ms in enumerate(stamps):
        frame=screenshot(run,'small',i)
        if i in (80,328,712):
            frame.save(out/f'small-{i}.png')
        rows.append([i,ms,label(frame,*masks),frame.getpixel((130,130))==(255,0,0),
                     int(np.all(np.asarray(frame)==[0,255,255],axis=2).sum())])
    (out/'small-frames.json').write_text(json.dumps(rows)+'\n')
    return dict(frames=len(rows),missing_red=[r[0] for r in rows if not r[3]],
                min_cyan=min(r[4] for r in rows[16:]),
                alerts=[r[0] for r in rows if r[2] in ('off','back','pause')])


def compare(city,small,gpx,base,out):
    a,b=programs(city,small,gpx)
    data=json.loads((base/'report.json').read_text())
    compatible(data,a)
    if check_base(base,data)!=a['basemap']['resource_sha256']:
        raise ValueError('北京图块与本次安装包不符')
    run=city/'west'
    result=dict(route=digest(gpx),iq=a['beta']['sha256'],small_iq=b['beta']['sha256'],
                city_tiles_in_bounds=coverage(base,a['bounds']))
    mem=measure(run,SLOTS,SECONDS,out)
    starts=[]
    for slot in SLOTS:
        src=run/('small.gpx' if slot=='small' else 'map.gpx')
        raw=with_heights(trajectory(gpx,START[slot]),b if slot=='small' else a,Path('build/cache'))
        if src.read_bytes()!=raw:
            raise ValueError('回放输入与计划不符')
        route=next(tracks(src))
        prg=digest(run/'control.prg' if slot=='control' else (small if slot=='small' else city)/'field.prg')
        if (run/f'{slot}.sha256').read_text().splitlines()!=[
                prg+'  /tmp/f.prg',digest(src)+'  /tmp/a.gpx']:
            raise ValueError('容器中的程序或输入与归档不同')
        start,actions,ms=read_schedule(run/f'{slot}.ui','field',plan=PLAN,seconds=SECONDS)
        starts.append(start)
        row=result[slot]=activity(run/f'{slot}.fit',route)
        levels=[float(v.text) for v in ET.fromstring(raw).iterfind('.//{*}trkpt/{*}ele')][:SECONDS+1]
        row.update(elevation=elevation(run/f'{slot}.fit'),input_range_m=[min(levels),max(levels)])
        row.update(prg=prg,playback=digest(src),actions_ms=actions,memory=mem[slot],
                   log_empty=not (run/f'{slot}.log').read_text().strip())
        if slot=='map':
            view=row['screen']=screen(run,ms,base,data,route,out,exclude_text=True)
            del view['free_frames'],view['free_title']
            grid=Grid(4)
            keys=[simulated_pixel(grid,*p) for p in route]
            frames=json.loads((out/'frames.json').read_text())
            view['delay']=timeline(frames,keys)
            tiles=[(x//grid.side,y//grid.side) for x,y in keys[:SECONDS]]
            view['changes']=[i for i in range(1,len(tiles)) if tiles[i]!=tiles[i-1]]
            view['displayed_changes']=[]
            last=None
            for frame,t,candidates,*_ in frames:
                if not candidates or max(candidates)>=SECONDS:
                    continue
                positions={tiles[i] for i in candidates}
                if len(positions)!=1:
                    continue
                pos=positions.pop()
                if last is not None and pos!=last:
                    view['displayed_changes'].append(dict(input_s=candidates,frame=frame,ms=t))
                    screenshot(run,slot,frame).save(out/f'change-{frame}.png')
                last=pos
        elif slot=='small':
            row['screen']=small_view(run,ms,out)
        else:
            screenshot(run,slot,340).save(out/'control.png')
    result['play_skew_ms']=max(starts)-min(starts)
    control,full=({c[0] for _,c in result[k]['fixes'] if len(c)==1} for k in SLOTS[:2])
    shown={i for i,_ in result['map']['screen']['delay']['first_ms']}
    result['map']['compared_gaps']=long_gaps(result['map'],control,shown)
    result['control']['compared_gaps']=long_gaps(result['control'],full,shown)
    result['unique_inputs']=dict(shared=sorted(control&full),only_control=sorted(control-full),
                                 only_map=sorted(full-control))
    (out/'report.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


def verify(result):
    if (result['play_skew_ms']>500 or len({result[k]['prg'] for k in SLOTS})!=3 or
            result['map']['playback']!=result['control']['playback']):
        raise ValueError('对照起播时差或程序异常')
    for k in SLOTS:
        row=result[k]
        d=row['decoded']
        if (not row['crc'] or not row['log_empty'] or d['issues'] or not d['timing_agrees']
                or d['pauses'] or d['laps']!=2 or len(d['actions']['manual'])!=1
                or row['timer_gps']!=len(row['fixes']) or not row['fixes'] or any(not c for _,c in row['fixes'])
                or row['memory']['unknown'] or row['memory']['samples']!=4*SECONDS):
            raise ValueError(f'{k} 活动、日志或内存需要复核')
        if k!='control':
            view=row['screen']
            if view['frames']!=4*SECONDS or any(i>=16 for i in view['missing_red']) or not view['min_cyan']:
                raise ValueError(f'{k} 路线画面或定位点异常')
    view=result['map']['screen']
    if (not view['changes'] or [x['input_s'] for x in view['displayed_changes']]!=[[i] for i in view['changes']]
            or any(view['states'].values()) or result['small']['screen']['alerts']
            or view['delay']['backwards'] or view['matched']<(4*SECONDS-16)*.90):
        raise ValueError('沿线提示或地图匹配需复核')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('city','small','gpx','base','out'):
        p.add_argument(key,type=Path)
    verify(compare(**vars(p.parse_args())))
