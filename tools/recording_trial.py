"""等速直线和连续转弯交替回放。合成 GPX 仅供模拟器使用。"""
import argparse
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from bundle import digest

BLOCK = 32
LEAD = 8
PHASES = ('straight','turns','straight','turns')
DURATION = LEAD*2+BLOCK*len(PHASES)
STOP = DURATION-3
GPX_SHA = '0c4590b13cf5aec45a7167e656404760b52621f3572468d3aac992d9367e2193'


def generate(path):
    # 在公开香港路线的一个点附近构造测试几何，固定海拔。每四步转向 90 度。
    lat,lon = 22.39456,114.36230
    origin = datetime(2025,1,1,tzinfo=timezone.utc)
    root = ET.Element('gpx',version='1.1',creator='FR255Pro synthetic',
                      xmlns='http://www.topografix.com/GPX/1/1')
    segment = ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
    x,y = -120,0
    for t in range(DURATION+1):
        pt = ET.SubElement(segment,'trkpt',lat=f'{lat+math.degrees(y/6371000):.10f}',
                           lon=f'{lon+math.degrees(x/6371000)/math.cos(math.radians(lat)):.10f}')
        ET.SubElement(pt,'ele').text = '190'
        ET.SubElement(pt,'time').text = (origin+timedelta(seconds=t)).isoformat().replace('+00:00','Z')
        index,step = divmod(t-LEAD,BLOCK)
        if 0<=index<len(PHASES) and PHASES[index]=='turns':
            x += math.sqrt(2)
            y += math.sqrt(2)*(1 if step%8<4 else -1)
        else:
            x += 2
    ET.ElementTree(root).write(path,encoding='utf-8',xml_declaration=True)
    return digest(path)


def phases(fixes):
    """按唯一匹配的 GPX 序号分段，忽略恰好落在分段边界上的点。"""
    indices = [index for _,index in fixes if index is not None]
    if any(a>b for a,b in zip(indices,indices[1:])):
        raise ValueError('回放输入点序倒退')
    result = []
    for i,kind in enumerate(PHASES):
        start = LEAD+i*BLOCK
        result.append(dict(kind=kind,start_s=start,
                           source_indices=sorted({n for n in indices if start<n<start+BLOCK})))
    return result


def callback_stats(text):
    from tools.field_stats import summarize
    expected = sum(line.startswith('FIX19,') and line.endswith(',1') for line in text.splitlines())
    stats = summarize(text,expected)
    if not stats['enough_samples'] or stats['fixes']>DURATION+1:
        raise ValueError('有效定位样本量与回放时长不符')
    return stats


def review(folder):
    from tools.activity_fit import distance_m,inspect
    from tools.fit_crosscheck import check
    from tools.replay_gaps import playback,report

    path = folder/'turns.gpx'
    if digest(path)!=GPX_SHA:
        raise ValueError('回放文件与固定几何不符')
    route = playback(path)
    log = folder/'profile.csv'
    total = sum(distance_m(a,b) for a,b in zip(route,route[1:]))
    result = dict(gpx_sha256=digest(path),points=len(route),input_length_m=round(total,3),
                  profile_sha256=digest(log),profile=callback_stats(log.read_text()))
    for name in ('probe','control'):
        fit = folder/(name+'.fit')
        decoded = check(fit)
        summary = inspect(fit,replay=path)
        if (decoded['timer_events']!=2 or decoded['pauses'] or decoded['laps']!=1
                or decoded['issues'] or summary['manual_laps'] or summary['distance_laps']
                or abs(summary['elapsed_s']-STOP)>2 or abs(summary['timer_window_s']-STOP)>2):
            raise ValueError('请核对回放起止和分圈时间，试验要求全程连续计时')
        times = report(fit,route,timeline=True)['fixes']
        runs = phases(times)
        counts = {kind:sum(len(p['source_indices']) for p in runs if p['kind']==kind)
                  for kind in ('straight','turns')}
        result[name] = dict(program_sha256=digest(folder/(name+'.prg')),decoded=decoded,
                            exceeds_full_input_m=round(max(0,summary['distance_m']-total),3),
                            fixes=times,phases=runs,distinct_points=counts,
                            **{k:summary[k] for k in ('elapsed_s','timer_gps','max_gap_s',
                               'distance_m','over_5s','replay','recording_seconds')})
    result['same_fix_times_and_indices'] = (result['probe']['fixes']==result['control']['fixes']
                                             and all(n is not None for t,n in result['probe']['fixes']))
    for key in ('program_sha256','decoded'):
        if result['probe'][key]==result['control'][key]:
            raise ValueError('不能复用相同的程序或 FIT')
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--review',action='store_true')
    args = parser.parse_args()
    if args.review:
        print(json.dumps(review(args.folder),indent=2,ensure_ascii=False))
    else:
        args.folder.mkdir(parents=True,exist_ok=True)
        print(generate(args.folder/'turns.gpx'))
