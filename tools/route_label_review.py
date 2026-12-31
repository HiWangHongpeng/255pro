"""独立复算沿线可见性，从模拟器逐帧核对地图、等高线标注和原厂 FIT。"""
import argparse
from collections import defaultdict
from functools import lru_cache
import json
from pathlib import Path

import numpy as np
from PIL import Image

from bundle import digest
from maps import compile_map,raster,tracks
from tools.ahead_trial import read_schedule,screenshot
from tools.combined_review import activity,identify,long_gaps,region
from tools.field_memory import measure
from tools.label_visibility import summary
from tools.nav_trials import geometry
from tools.pulse_trial import PLAN
from tools.route_label_trial import playback,validate,SECONDS,START

SLOTS = ('control','plain','map')


def coverage(source,programs):
    gpx,dem,osm = [source/key for key in ('west.gpx','dem.npz','beijing-route.osm')]
    if (digest(dem)!='08cadc391191edd5812b46c336d275f2ec70917bdaa0d5bb40d28dad619657e3'
            or digest(osm)!='ac3ca241f8129b8de2808189dd500e02c7eda4ba815ca5368a2478042ed0d273'):
        raise ValueError('需要西山测试的原始高程与路网')
    route = np.asarray(next(tracks(gpx)))
    dist = np.r_[0,np.cumsum(np.linalg.norm(np.diff(geometry(route),axis=0),axis=1))]
    steps = np.r_[np.arange(0,dist[-1],10),dist[-1]]
    points = np.stack([np.interp(steps,dist,v) for v in route.T],axis=1)
    reports = dict(samples=len(steps),length_m=round(float(dist[-1]),1))
    groups,maps = {},{}
    for slot in ('plain','map'):
        params,tiles = compile_map(gpx,dem,osm,20,4,1,250,route_labels=slot=='map')
        if len(tiles.labels)!=programs[slot]['contour_labels']:
            raise ValueError('标注数量与构建报告不同')
        maps[slot] = (params,tiles)
        lon,lat,sx,sy = params
        col,row,u,v,_ = np.array([[i,j,*label] for (i,j),label in tiles.labels.items()]).T
        views = []
        for x,y in points:
            dx = int(2-(x-lon)*sx)+64*col+u-130
            dy = int(2-(lat-y)*sy)+64*row+v-130
            views.append(set(np.flatnonzero((np.abs(dx)<=92)&(dy>=-42)&(dy<=20)&
                                             ((np.abs(dx)>=32)|(np.abs(dy)>=20))).tolist()))
        groups[slot] = np.array(list(map(bool,views)))
        reports[slot] = dict(**summary(steps,views),labels=len(tiles.labels),
                             section=int(groups[slot][(steps>=41680)&(steps<=49760)].sum()),
                             cross=sum(x<22 or y<12 for x,y,h in tiles.labels.values()))
    if maps['map']!=maps['plain']:
        raise ValueError('标注调整改变了地图几何')
    reports.update(gained=int((groups['map']&~groups['plain']).sum()),
                   lost=int((~groups['map']&groups['plain']).sum()))
    return reports,maps


def references(route,params,tiles):
    lon,lat,sx,sy = params
    pixels = []
    times = defaultdict(list)
    images = []
    @lru_cache(maxsize=64)
    def tile(i,j):
        return raster(tiles,i,j)
    for index,p in enumerate(route):
        x,y = [int(deg*2**31/180)*180/2**31 for deg in p]
        ox,oy = int(2-(x-lon)*sx),int(2-(lat-y)*sy)
        pixels.append((ox,oy))
        if (ox,oy) not in times:
            im = Image.new('RGB',(260,260))
            for i in range(-ox//64,(259-ox)//64+1):
                for j in range(-oy//64,(259-oy)//64+1):
                    if (i,j) in tiles:
                        im.paste(tile(i,j),(ox+64*i,oy+64*j))
            images.append(region(im))
        times[ox,oy].append(index)
    return pixels,(list(times.values()),np.stack(images))


@lru_cache(maxsize=1)
def numerals():
    # 来自首轮 SDK 9.3.0 无遮挡的五个字样，人工逐一核对高度，按数字中心对齐。
    path = Path('docs/measurements/beijing/route-labels/digits.png')
    if digest(path)!='62a810fd0c979dc8f21e2b056fdb0976d5b1a15da43ea7be97c4d686bf04d8b8':
        raise ValueError('等高线数字模板变化')
    with Image.open(path) as im:
        masks = (np.asarray(im)==[255,170,85]).all(axis=2).reshape(5,25,45)
    return dict(zip(range(320,401,20),masks,strict=True))


def label_pixels(im,origin,labels):
    # 限定在等高线数字可能出现的区域，排除上下方的运动信息。
    orange = (np.asarray(im)[76:163,16:245]==[255,170,85]).all(axis=2)
    y,x = np.nonzero(orange)
    x,y = x+16,y+76
    detected = []
    if origin is not None and len(x):
        for (i,j),(u,v,height) in labels.items():
            a,b = origin[0]+64*i+u,origin[1]+64*j+v
            if abs(a-130)>92 or not 88<=b<=150 or (abs(a-130)<32 and abs(b-130)<20):
                continue
            mask = numerals().get(height)
            if mask is None:
                continue
            window = orange[b-88:b-63,a-38:a+7]
            if np.array_equal(window,mask):
                detected.append([a,b,height,int(mask.sum()),u<22 or v<12])
    return len(x),detected


def screen(run,slot,reference,pixels,tiles,stamps,out):
    first,frames = {},[]
    for index,ms in enumerate(stamps):
        if ms<4000:
            continue
        im = screenshot(run,slot,index)
        ids,q = identify(im,reference,exclude_text=True,exclude_memory=True)
        red = im.getpixel((130,130))==(255,0,0)
        sec = ids[0] if red and len(ids)==1 else None
        if sec is not None:
            first.setdefault(sec,ms)
        count,labels = label_pixels(im,None if sec is None else pixels[sec],tiles.labels)
        if index in (48,120,180,376,488):
            im.save(out/f'{slot}-{index}.png')
        frames.append([index,ms,sec,q,red,count,labels])
    (out/f'{slot}-frames.json').write_text(json.dumps(frames,separators=(',',':'))+'\n')
    eligible = [i for i in range(4,SECONDS-2) if not 25<=i<=36 and pixels.count(pixels[i])==1]
    samples = sorted(first[i]-1000*i for i in eligible if i in first)
    rank = (len(eligible)*95+99)//100
    return dict(frames=len(frames),identified=sum(row[2] is not None for row in frames),
                no_red=sum(not row[4] for row in frames),orange=sum(row[5]>=10 for row in frames),
                labels=sum(bool(row[6]) for row in frames),shown=sorted(first),
                partial=[row[0] for row in frames if row[5]!=sum(item[3] for item in row[6])],
                cross=sum(any(item[4] for item in row[6]) for row in frames),
                eligible=len(eligible),matched=len(samples),missing=[i for i in eligible if i not in first],
                p95_ms=samples[rank-1] if rank<=len(samples) else None)


def review(new,old,source,out):
    run = new/'label-run'
    gpx = source/'west.gpx'
    if (run/'map.gpx').read_bytes()!=playback(new,old,gpx):
        raise ValueError('回放坐标或高程变化')
    programs = {slot:validate(path,gpx) for slot,path in [('plain',old),('map',new)]}
    report,maps = coverage(source,programs)
    files = {s:dict(prg=m['programs']['field.prg']['sha256'],iq=m['beta']['sha256'],
                    iq_bytes=m['beta']['bytes'],coverage=m['coverage']) for s,m in programs.items()}
    files['control'] = dict(prg=digest(run/'control.prg'))
    route = list(next(tracks(run/'map.gpx')))
    pixels,ref = references(route,*maps['map'])
    bounds = [(-x//64,-y//64,(259-x)//64,(259-y)//64) for x,y in pixels]
    changes = [i for i in range(1,SECONDS+1) if bounds[i]!=bounds[i-1]]
    result = dict(programs=files,offset_m=START,seconds=SECONDS,gpx=digest(run/'map.gpx'),
                  changes=changes,coverage=report)
    mem = measure(run,SLOTS,SECONDS,out)
    plan = dict(PLAN,stop=1000*SECONDS,save=1000*SECONDS+400)
    starts,inputs = [],{}
    for slot in SLOTS:
        if (run/f'{slot}.sha256').read_text().splitlines()!=[
            files[slot]['prg']+'  /tmp/f.prg',result['gpx']+'  /tmp/a.gpx']:
            raise ValueError('设备侧程序或 GPX 不同')
        start,actions,ms = read_schedule(run/f'{slot}.ui','field',plan=plan,seconds=SECONDS)
        starts.append(start)
        stats = activity(run/f'{slot}.fit',route)
        inputs[slot] = {ids[0] for _,ids in stats['fixes'] if len(ids)==1}
        result[slot] = dict(**stats,actions_ms=actions,memory=mem[slot],
                            max_deviation_ms=max(abs(t-i*250-125) for i,t in enumerate(ms)))
        if slot!='control':
            result[slot]['display'] = screen(run,slot,ref,pixels,maps[slot][1],ms,out)
    for slot in SLOTS:
        other = 'control' if slot!='control' else 'map'
        shown = result['plain' if slot=='plain' else 'map']['display']['shown']
        result[slot]['gaps'] = long_gaps(result[slot],inputs[other],set(shown))
    result['start_spread_ms'] = max(starts)-min(starts)
    result['common'] = sorted(set.intersection(*inputs.values()))
    (out/'report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('new','old','source','out'):
        parser.add_argument(key,type=Path)
    review(**vars(parser.parse_args()))
