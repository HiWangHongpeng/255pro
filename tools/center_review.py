"""核对三组北京原厂 FIT、位置、实际切图时刻、比例尺和 SDK 内存读数。"""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path

import numpy as np

from bundle import digest
from maps import tracks
from tools.ahead_trial import read_schedule,screenshot
from tools.beijing import Grid
from tools.beijing_center import Center
from tools.beijing_resources import check
from tools.beijing_trial import expected_view,simulated_pixel
from tools.center_trial import SLOTS,SECONDS,START,SPEED,WAY,playback
from tools.combined_review import activity,identify,long_gaps,region
from tools.field_memory import measure
from tools.label_trial import compare_programs,read
from tools.pulse_trial import PLAN


def levels(route,enabled):
    # 同一段往返必须保留边界缓冲的历史状态。无内层的对照组始终为四米。
    inner = Center()
    active = False
    result = []
    for point in route:
        x,y = simulated_pixel(inner,*point)
        margin = min(x,inner.cols*inner.side-1-x,y,inner.rows*inner.side-1-y)
        active = enabled and margin >= (131 if active else 155)
        result.append(2 if active else 4)
    return result


def references(folder,route,scales):
    meta = read(folder/'report.json')
    times = defaultdict(list)
    images = []
    grid = {2:Center(),4:Grid(4)}
    for i,(point,mpp) in enumerate(zip(route,scales,strict=True)):
        key = (mpp,*simulated_pixel(grid[mpp],*point))
        if key not in times:
            im = expected_view(folder,meta,*point,active=i>0 and scales[i-1]==2)
            images.append(region(im))
        times[key].append(i)
    return list(times.values()),np.stack(images)


def latency(first,candidates):
    # 未命中按无穷大排在末尾，命中数不够则不报告 P95。
    available = [group[0] for group in candidates if len(group)==1 and
                 4<=group[0]<SECONDS-2 and not 25<=group[0]<=36]
    values = sorted(first[i]-i*1000 for i in available if i in first)
    rank = (95*len(available)+99)//100
    return dict(eligible=len(available),hits=len(values),missing=[i for i in available if i not in first],
                p95_ms=values[rank-1] if rank and rank<=len(values) else None,
                min_ms=min(values,default=None),max_ms=max(values,default=None))


def screen(run,slot,folder,route,stamps,output):
    scales = levels(route,slot=='map')
    reference = references(folder,route,scales)
    rows,changes,first = [],[],{}
    scales_seen = Counter()
    legends = defaultdict(Counter)
    last = None
    cache = {}
    for frame,ms in enumerate(stamps):
        if ms<4000:
            continue
        im = screenshot(run,slot,frame)
        red = im.getpixel((130,130))==(255,0,0)
        key = im.crop((34,76,226,156)).tobytes()
        if key not in cache:
            cache[key] = identify(im,reference)
        ids,match = cache[key]
        index = ids[0] if red and len(ids)==1 else None
        mpp = None
        if index is not None:
            mpp = scales[index]
            first.setdefault(index,ms)
            scales_seen[mpp]+=1
            if last!=mpp:
                changes.append(dict(frame=frame,ms=ms,input=index,mpp=mpp))
                last=mpp
            # 比例尺字符位于黑底文字框内，分别核对整段白色字形。
            legends[mpp][im.crop((109,204,151,220)).tobytes()]+=1
        if frame in (60,120,168,196,400,624,660,748):
            im.save(output/f'{slot}-{frame}.png')
        rows.append([frame,ms,index,mpp,match,red])
    (output/f'{slot}-frames.json').write_text(json.dumps(rows,separators=(',',':'))+'\n')
    from hashlib import sha256
    legend_hash = {level:{sha256(k).hexdigest():v for k,v in counts.items()}
                   for level,counts in legends.items()}
    shown = [row[2] for row in rows if row[2] is not None]
    return dict(frames=len(rows),identified=len(shown),missing_red=sum(not r[-1] for r in rows),
                backwards=sum(a>b for a,b in zip(shown,shown[1:])),levels=dict(scales_seen),
                min_score=min((r[4] for r in rows if r[2] is not None),default=None),
                legend=legend_hash,changes=changes,shown=sorted(first),delay=latency(first,reference[0]))


def bracket(fixes,timers,sec):
    """找出横跨切图点的相邻 FIT 定位。不能跨暂停或未能唯一定位的采样。"""
    candidates = []
    for (a,first),(b,second) in zip(fixes,fixes[1:]):
        if len(first)!=1 or len(second)!=1 or not first[0]<sec<=second[0]:
            continue
        if not any(start<=a<b<=end for start,end in timers):
            continue
        candidates.append(dict(inputs=[first[0],second[0]],times_s=[a,b],gap_s=b-a))
    return candidates[0] if len(candidates)==1 else None


def crossings(result,expected):
    changes = result['map']['display']['changes'][1:]
    cuts = [i for i in range(1,SECONDS+1) if expected[i-1]!=expected[i]]
    rows = []
    for i,sec in enumerate(cuts):
        change = changes[i] if i<len(changes) and changes[i]['mpp']==expected[sec] else None
        fit = {name:bracket(result[name]['fixes'],result[name]['timers'],sec) for name in SLOTS}
        rows.append(dict(input=sec,mpp=expected[sec],first_visible=change,
                         nominal_delay_ms=None if not change else change['ms']-sec*1000,fit=fit))
    return rows


def review(city,base,pbf,out):
    run = city/'center-run'
    gpx = run/'map.gpx'
    if gpx.read_bytes()!=playback(city,pbf):
        raise ValueError('步道 GPX 与制图路网或 DEM 不一致')
    route = list(next(tracks(gpx)))
    programs = compare_programs(city,base)
    if read(city/'report.json')['outer_sha256']!=read(base/'report.json')['resource_sha256']:
        raise ValueError('需要直接来源于对照底图的二米版')
    programs['control'] = dict(prg=digest(run/'control.prg'))
    inputs,starts = {},[]
    mem = measure(run,SLOTS,SECONDS,out)
    plan = dict(PLAN,stop=1000*SECONDS,save=1000*SECONDS+400)
    result = dict(programs=programs,gpx=digest(gpx),way=WAY,seconds=SECONDS,start_m=START,speed_m_s=SPEED)
    for slot in SLOTS:
        if (run/f'{slot}.sha256').read_text().splitlines()!=[
                programs[slot]['prg']+'  /tmp/f.prg',result['gpx']+'  /tmp/a.gpx']:
            raise ValueError('设备侧程序或轨迹不一致')
        start,actions,stamps = read_schedule(run/f'{slot}.ui','field',plan=plan,seconds=SECONDS)
        starts.append(start)
        stats = activity(run/f'{slot}.fit',route)
        inputs[slot] = {ids[0] for _,ids in stats['fixes'] if len(ids)==1}
        row = dict(**stats,memory=mem[slot],actions_ms=actions,
                   max_deviation_ms=max(abs(t-i*250-125) for i,t in enumerate(stamps)))
        if slot!='control':
            path = base if slot=='plain' else city
            programs[slot]['resource'] = check(path)
            row['display'] = screen(run,slot,path,route,stamps,out)
        result[slot] = row
    for slot in SLOTS:
        other = 'map' if slot=='control' else 'control'
        display = result[slot if slot!='control' else 'map']['display']
        result[slot]['gaps'] = long_gaps(result[slot],inputs[other],set(display['shown']))
    result['crossings'] = crossings(result,levels(route,True))
    result['common'] = sorted(set.intersection(*inputs.values()))
    result['start_spread_ms'] = max(starts)-min(starts)
    (out/'report.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('city','base','pbf','out'):
        parser.add_argument(name,type=Path)
    report = review(**vars(parser.parse_args()))
    for slot in SLOTS:
        row = report[slot]
        print(slot,row['memory'],row['timer_gps'],row['max_gap_s'],row['summary_input'])
        if 'display' in row:
            print({k:v for k,v in row['display'].items() if k!='shown'})
