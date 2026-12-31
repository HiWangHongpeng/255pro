"""北京四米图六方向回放。比较 FIT 里程、球面距离和未按纬度缩放的经纬差。"""
from functools import lru_cache
import json
from pathlib import Path
from bisect import bisect_left

from tools.beijing_mile import GRID,NORTH,WEST,SECONDS,SLOTS,demo,review,verify,playback as make_gpx
from tools.distance_trial import compare,cumulative,paired

LEGS=(('NE',1,-1),('E',2,0),('SE',1,1),('S',0,2),('W',-2,0),('N',0,-2))
STEP=SECONDS//len(LEGS)


def pixel(i):
    if not 0<=i<SECONDS+5:
        raise ValueError('轨迹点号越界')
    x=28*GRID.side-2*STEP
    y=43*GRID.side-STEP//2
    for j,(_,dx,dy) in enumerate(LEGS):
        steps=max(0,i-j*STEP)
        if j+1<len(LEGS):
            steps=min(STEP,steps)
        x+=dx*steps
        y+=dy*steps
    return x,y


def point(i):
    x,y=pixel(i)
    return round(WEST+x/GRID.sx,8),round(NORTH-y/GRID.sy,8)


def playback():
    return make_gpx(point)

MILE=1609.34
name='axes'


@lru_cache(maxsize=1)
def route():
    return tuple(point(i)[::-1] for i in range(SECONDS+5))


def sample_id(position):
    from tools.activity_fit import distance_m
    if position is None:
        return None
    matches=[i for i,p in enumerate(route()) if distance_m(p,position)<=1]
    if len(matches)!=1:
        raise ValueError('需要唯一匹配的 GPX 坐标')
    return matches[0]


def directions(points,models):
    result={}
    for n,(label,_,_) in enumerate(LEGS):
        segment=[p for p in points if n*STEP<=p[0]<=(n+1)*STEP]
        block=compare(segment,models)
        block['fit_to_sphere']=round(block['fit_m']/block['sphere_m'],4)
        result[label]=block
    return result


def forecast(models):
    """固定模拟器距离圈阈值。离散轨迹第一次达到阈值的点号，不外推。"""
    results={}
    for key,values in models.items():
        stop=min(len(values),SECONDS+1)
        idx=bisect_left(values,MILE,0,stop)
        results[key]=idx if idx<stop else None
    return results


def distance_rows(path,fixes):
    from tools.activity_fit import read_activity,timed_records
    from tools.fit_distance import aligned
    _,messages,_,windows=read_activity(path,compact=True)
    records=[m for m in messages if m.name=='record']
    active=[r for r in timed_records(records,windows)
            if r.position_lat is not None and r.position_long is not None]
    points=[]
    for r,(t,i) in zip(active,fixes,strict=True):
        if (r.timestamp-windows[0][0])/1000!=t or abs(t-i)>3:
            raise ValueError('输入点与计时记录相差超过 3 秒或记录顺序改变')
        points.append((i,r.distance))
    return points,aligned(records,windows)


def analyse(run,result):
    models=cumulative(route())
    result['threshold_m']=MILE
    result['predicted_input']=forecast(models)
    samples={}
    for slot in SLOTS:
        stats=result[slot]
        points,matched=distance_rows(run/f'{slot}.fit',stats['fixes'])
        stats.update(aligned=matched,models=compare(points,models),legs=directions(points,models),
                     cumulative_m=[d for i,d in points])
        samples[slot]=points
    for mode in ('auto','manual'):
        result[mode]['comparison']=paired(samples[mode+'-map'],samples[mode+'-control'])


def east_baseline(run):
    """在相同点号区间重算上一次纯东向试验，防止把尾部截断算成模型误差。"""
    from bundle import digest
    from tools.beijing_mile import point as east
    base=json.loads(Path('docs/measurements/beijing/mile/report.json').read_text())
    models=cumulative([east(i)[::-1] for i in range(SECONDS+5)])
    result=dict(predicted_input=forecast(models))
    for slot in SLOTS:
        path=run/f'{slot}.fit'
        if digest(path)!=base[slot]['decoded']['sha256']:
            raise ValueError('需要此前东向直线的原始 FIT')
        points,matched=distance_rows(path,base[slot]['fixes'])
        result[slot]=dict(aligned=matched,models=compare(points,models),
                          cumulative_m=[d for i,d in points])
    return result


def chart(stats):
    """仅展示地图组 FIT 实际位置，按输入点号取球面参考，不插补 FIT。"""
    values=cumulative(route())
    return dict(lap=stats['lap_inputs'][0],samples=[
        [i,d,round(values['sphere_m'][i],2),round(values['equal_angle_m'][i],2)]
        for (_,i),d in zip(stats['fixes'],stats['cumulative_m'],strict=True)])


if __name__=='__main__':
    import argparse
    import sys
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--archive',action='store_true')
    parser.add_argument('--demo',type=Path)
    parser.add_argument('--east',type=Path,help='可选的前次东向 mile 原始目录')
    args=parser.parse_args()
    if args.output.resolve()==Path('docs/measurements/beijing/axes').resolve():
        parser.error('请使用独立的复核目录')
    trial=sys.modules[__name__]
    data=review(args.folder,args.output,archive=args.archive,trial=trial)
    print('预测分圈点号',data['predicted_input'])
    for slot in SLOTS:
        row=data[slot]
        print(slot,row['lap_inputs'],row['models'],row['memory']['max_displayed_kB'])
    verify(data)
    if args.east:
        (args.output/'east.json').write_text(json.dumps(east_baseline(args.east),indent=2)+'\n')
    if args.demo:
        demo(args.folder,args.demo,trial=trial)
