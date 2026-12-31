"""在标注和原底图中匹配相同位置，检查数字、定位、分圈、暂停及 FIT。"""
import argparse
import json
from pathlib import Path

import numpy as np

from bundle import digest
from maps import tracks
from tools.ahead_trial import read_schedule,screenshot
from tools.beijing import Grid
from tools.beijing_labels import glyph
from tools.beijing_resources import check
from tools.beijing_trial import simulated_pixel
from tools.combined_review import activity,identify,references,long_gaps
from tools.field_memory import measure
from tools.label_trial import programs,playback,read,SECONDS,SLOTS,START
from tools.pulse_trial import PLAN


def visible(frame,pixel,labels):
    px,py = pixel
    heights = []
    for x,y,h,mask in labels:
        l,t = x-px+130,y-py+130
        if l<0 or t<0 or t+10>260 or l+mask.shape[1]>260:
            continue
        area = frame[t:t+10,l:l+mask.shape[1]]
        if np.all(area[mask]==[255,170,85]):
            heights.append(h)
    return heights


def screen(run,slot,base,route,pixels,labels,stamps,out):
    reference = references(base,read(base/'report.json'),route)
    first,frames = {},[]
    for index,ms in enumerate(stamps):
        if ms<4000:
            continue
        im = screenshot(run,slot,index)
        ids,q = identify(im,reference)
        red = im.getpixel((130,130))==(255,0,0)
        sec = ids[0] if red and len(ids)==1 else None
        heights = []
        if sec is not None:
            first.setdefault(sec,ms)
            heights = visible(np.asarray(im),pixels[sec],labels)
        if index in (48,120,248,376,460):
            im.save(out/f'{slot}-{index}.png')
        frames.append([index,ms,sec,q,red,heights])
    (out/f'{slot}-frames.json').write_text(json.dumps(frames,separators=(',',':'))+'\n')
    eligible = [i for i in range(4,SECONDS-2) if not 25<=i<=36 and pixels.count(pixels[i])==1]
    samples = sorted(first[i]-1000*i for i in eligible if i in first)
    rank = (len(eligible)*95+99)//100
    return dict(frames=len(frames),identified=sum(s is not None for _,_,s,*_ in frames),
                no_red=sum(not row[4] for row in frames),labels=sum(bool(row[-1]) for row in frames),
                both=sum(len(row[-1])==2 for row in frames),shown=sorted(first),
                eligible=len(eligible),matched=len(samples),missing=[i for i in eligible if i not in first],
                p95_ms=samples[rank-1] if rank<=len(samples) else None)


def review(city,plain,gpx,out):
    run = city/'label-run'
    source = run/'map.gpx'
    if source.read_bytes()!=playback(city,gpx):
        raise ValueError('回放坐标或高程变化')
    files = programs(city,plain)
    files['control'] = dict(prg=digest(run/'control.prg'))
    for slot,path in [('plain',plain),('map',city)]:
        files[slot]['resource'] = check(path)
    route = list(next(tracks(source)))
    grid = Grid(4)
    pixels = [simulated_pixel(grid,*point) for point in route]
    bounds = [((x-130)//grid.side,(y-130)//grid.side,(x+129)//grid.side,(y+129)//grid.side)
              for x,y in pixels]
    changes = [i for i in range(1,SECONDS+1) if bounds[i]!=bounds[i-1]]
    labels = []
    low,high = np.min(pixels,axis=0)-130,np.max(pixels,axis=0)+130
    for key,x,y,h,left,top,err in read(city/'labels.json')['rows']:
        a,b = key%grid.cols*grid.side+left,key//grid.cols*grid.side+top
        if low[0]<=a<=high[0] and low[1]<=b<=high[1]:
            labels.append((a,b,h,glyph(h)))
    result = dict(programs=files,offset_m=START,seconds=SECONDS,gpx=digest(source),
                  changes=changes,heights=[r[2] for r in labels])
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
            result[slot]['display'] = screen(run,slot,city if slot=='map' else plain,
                                            route,pixels,labels,ms,out)
    for slot in SLOTS:
        other = 'control' if slot!='control' else 'map'
        shown = result['plain' if slot=='plain' else 'map']['display']['shown']
        result[slot]['gaps'] = long_gaps(result[slot],inputs[other],set(shown))
    result['start_spread_ms'] = max(starts)-min(starts)
    result['common'] = sorted(set.intersection(*inputs.values()))
    (out/'report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('city','plain','gpx','out'):
        parser.add_argument(name,type=Path)
    review(**vars(parser.parse_args()))
