"""对照西山回放的首帧、原厂 FIT、模拟器内部定位与绘图时钟。"""
import argparse
import json
from pathlib import Path

from bundle import PROJECT,digest
from maps import tracks
from tools.ahead_trial import read_schedule,screenshot
from tools.beijing import Grid
from tools.beijing_resources import check
from tools.beijing_trial import simulated_pixel
from tools.combined_review import activity,identify,references
from tools.field_memory import measure
from tools.fit_elevation import inspect as elevation
from tools.west_review import timeline
from tools.west_trial import PLAN,SECONDS

BASELINE=PROJECT/'docs/measurements/beijing/west51'
SLOTS=('control','map','trace')
HZ=20
STRIDE=HZ//4
OFFSET=STRIDE//2


def read(path):
    return json.loads(path.read_text())


def percentile(samples,total):
    rank=(total*95+99)//100
    return sorted(samples)[rank-1] if 0<rank<=len(samples) else None


def clock(log,keys):
    """对每次回调取下一次重绘。若被新回调覆盖，旧回调单独列出。"""
    indices={k:i for i,k in enumerate(keys)}
    if len(indices)!=len(keys):
        raise ValueError('诊断需要所有输入的北京像素唯一')
    pending=None
    events=[]
    last=-1
    gaps=[]
    seen=set()
    for line in log.splitlines():
        parts=line.split(',')
        name=parts[0]
        if name not in ('EMPTY','FIX','DRAW') or len(parts)!=(3 if name=='EMPTY' else 5):
            raise ValueError('诊断日志格式或程序异常')
        start,end=map(int,parts[1:3])
        if not last<=start<=end:
            raise ValueError('程序时钟倒退')
        last=end
        if name=='EMPTY':
            gaps.append([start,end])
            pending=None
            continue
        pixel=tuple(map(int,parts[3:]))
        if pixel not in indices:
            raise ValueError('出现无法对应测试输入的定位')
        sec=indices[pixel]
        if name=='FIX':
            pending=[sec,start,end,None,None]
            events.append(pending)
        else:
            if pending is not None:
                if pending[0]!=sec:
                    raise ValueError('绘制中心和最近一次定位不符')
                pending[3:]=[start,end]
                pending=None
            seen.add(sec)
    if not events:
        raise ValueError('缺少定位回调')
    eligible=[v for v in events if 4<=v[0]<SECONDS-2]
    received={row[0] for row in eligible}
    drawn={row[0] for row in eligible if row[4] is not None}
    delays=[b-a for _,a,_,_,b in eligible if b is not None]
    cost=[b-a for _,_,_,a,b in eligible if b is not None]
    if not delays or any(i not in received for i in seen if 4<=i<SECONDS-2):
        raise ValueError('定位和渲染记录不完整')
    return dict(events=events,empty=gaps,callbacks=len(eligible),unique=len(received),
                repeated=len(eligible)-len(received),missing_fix=sorted(set(range(4,SECONDS-2))-received),
                missing_draw=sorted(received-drawn),undrawn_callbacks=len(eligible)-len(delays),
                first_render_p95_ms=percentile(delays,len(eligible)),max_observed_ms=max(delays),
                render_cost_p95_ms=percentile(cost,len(cost)),max_render_cost_ms=max(cost))


def samples(data,zero,stamps):
    if len(data)!=SECONDS*HZ:
        raise ValueError('20 Hz 帧数不符')
    previous=-1
    last=zero
    rows=[]
    for i,(begin,end,frame) in enumerate(data):
        if (not all(type(x) is int for x in (begin,end,frame)) or not last<=begin<=end
                or not previous<=frame<=previous+1 or frame<0 or abs(end-zero-25-i*50)>1000):
            raise ValueError('采样时序或画面编号异常')
        rows.append([begin-zero,end-zero,frame])
        previous,last=frame,end
    if [t for _,t,_ in rows[OFFSET::STRIDE]]!=stamps:
        raise ValueError('4 Hz 与高频采样时间不一致')
    return rows


def observation(rows,shots,keys,targets):
    frames=[[i,ms,shots[n][0]] for i,(_,ms,n) in enumerate(rows)]
    fast=timeline(frames,keys)
    phases=[timeline(frames[offset::STRIDE],keys) for offset in range(STRIDE)]
    sparse=phases[OFFSET]
    extra=sorted(set(sparse['missing'])-set(fast['missing']))
    gaps=[b[1]-a[0] for a,b in zip(rows,rows[1:])]
    misses=[]
    for sec in fast['missing']:
        before=[i for i,_,c in frames if len(c)==1 and c[0]<sec]
        after=[i for i,_,c in frames if len(c)==1 and c[0]>sec]
        a=before[-1] if before else None
        b=after[0] if after else None
        if a is None or b is None or b!=a+1:
            misses.append([sec,None,None,None])
        else:
            misses.append([sec,frames[a][2][0],frames[b][2][0],gaps[a]])
    valid=[shots[n] for _,_,n in rows[4*HZ:]]
    return dict(hz20=fast,hz4=sparse,only_hz20=extra,missing_windows=misses,
                phase_missing=[v['missing'] for v in phases],
                prior_recovered=sorted(set(targets)-set(fast['missing'])),
                repeats=sorted(set(targets)&set(fast['missing'])),
                p95_gap_ms=percentile(gaps,len(gaps)),max_gap_ms=max(gaps),
                captures=len(rows),images=len(shots),unmatched_after_4s=sum(not s[0] for s in valid),
                no_position_after_4s=sum(not s[2] for s in valid))


def compare(run,base,out):
    old=read(BASELINE/'report.json')
    if digest(run/'map.gpx')!=old['map']['playback']:
        raise ValueError('与上一轮回放输入不同')
    data=read(base/'report.json')
    if check(base,data)!=read(BASELINE/'city.json')['basemap']['resource_sha256']:
        raise ValueError('参考底图不一致')
    route=next(tracks(run/'map.gpx'))
    grid=Grid(4)
    keys=[simulated_pixel(grid,*p) for p in route]
    ref=references(base,data,route)
    targets=old['map']['screen']['delay']['missing']
    result=dict(historical=targets,playback=old['map']['playback'])
    memory=measure(run,SLOTS,SECONDS,out)
    starts=[]
    for slot in SLOTS:
        zero,actions,stamps=read_schedule(run/f'{slot}.ui','field',plan=PLAN,seconds=SECONDS)
        starts.append(zero)
        prg=(run/f'{slot}.sha256').read_text().splitlines()
        if (len(prg)!=2 or prg[1]!=result['playback']+'  /tmp/a.gpx'
                or not prg[0].endswith('  /tmp/f.prg') or len(prg[0].split()[0])!=64):
            raise ValueError('容器中的程序或输入记录无效')
        program=prg[0].split()[0]
        if slot!='trace' and program!=old[slot]['prg']:
            raise ValueError('与上一轮程序不同')
        log=(run/f'{slot}.log').read_text().strip()
        if slot!='trace' and log:
            raise ValueError('常规程序日志非空')
        times=samples(read(run/slot/'times.json'),zero,stamps)
        path=run/f'{slot}.fit'
        row=result[slot]=activity(path,route)
        row.update(actions_ms=actions,memory=memory[slot],prg=program,height=elevation(path))
        if slot=='control':
            continue
        shots=[]
        for n in range(times[-1][-1]+1):
            im=screenshot(run,slot,n)
            candidates,score=identify(im,ref,exclude_text=True)
            shots.append([candidates,score,im.getpixel((130,130))==(255,0,0)])
        (out/f'{slot}-frames.json').write_text(json.dumps(dict(times=times,shots=shots))+'\n')
        view=row['view']=observation(times,shots,keys,targets)
        got={c[0] for _,c in row['fixes'] if len(c)==1}
        view['missing_but_in_fit']=sorted(set(view['hz20']['missing'])&got)
        if slot=='trace':
            trace=row['clock']=clock(log,keys)
            missed=set(trace['missing_fix'])|set(trace['missing_draw'])
            view['drawn_but_unseen']=sorted(set(view['hz20']['missing'])-missed)
            view['seen_without_draw']=sorted(missed-set(view['hz20']['missing']))
    result['skew_ms']=max(starts)-min(starts)
    (out/'report.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


def verify(r):
    if r['skew_ms']>500 or len({r[k]['prg'] for k in SLOTS})!=3:
        raise ValueError('起播时间或测试程序不符')
    for k in SLOTS:
        row=r[k]
        d=row['decoded']
        if (not row['crc'] or d['issues'] or not d['timing_agrees'] or d['pauses'] or d['laps']!=2
                or len(d['actions']['manual'])!=1 or not row['fixes'] or any(not c for _,c in row['fixes'])
                or row['memory']['unknown'] or row['memory']['samples']!=800):
            raise ValueError(f'{k} 需要核对活动或内存')
        if k!='control':
            view=row['view']
            if (view['hz20']['backwards'] or view['unmatched_after_4s'] or view['no_position_after_4s']
                    or view['hz20']['eligible']!=194 or view.get('seen_without_draw')):
                raise ValueError(f'{k} 需检查画面与定位对应关系')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('run','base','out'):
        p.add_argument(k,type=Path)
    verify(compare(**vars(p.parse_args())))
