"""去程偏航后长时间停在超过 80 米外的错误路段，再回到正确去程。"""
import argparse
from datetime import datetime,timedelta
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from tools.ahead_trial import reference,screenshot
from tools.drift_trial import PLAN as BASE
from tools.nav_trials import geometry,nearest
from tools.return_guard_trial import review_pair

SECONDS = 171
PLAN = dict(BASE,stop=SECONDS*1000,save=SECONDS*1000+400)
TAGS = ('far-old','far-new')
START,RETURN = 76,146
SHOTS = (10,30,73,90,110,119,126,131,141,151,161,168)


def trajectory(source):
    route,xy,distance = reference(source)
    t = np.arange(SECONDS+8)
    along = np.minimum(351+2*t,375)
    # 反复移动十米。位于另一段山径，离起测位置超过 80 米。
    along[START:RETURN] = 51260+2*(5-np.abs(t[:RETURN-START]%10-5))
    along[RETURN:] = 377+2*(t[RETURN:]-RETURN)
    coords = np.stack([np.interp(along,distance,v) for v in route.T],axis=1)
    coords[36:START,1] -= np.minimum(60,3*(t[36:START]-36))/111320
    mid = (route.max(axis=0)+route.min(axis=0))/2
    points = (coords-mid)*[111320*np.cos(np.radians(mid[1])),-111320]
    offsets = nearest(points,xy)
    drift = points[START:RETURN]
    separation = np.linalg.norm(drift[:,None,:]-points[12:53],axis=2)
    if (np.flatnonzero(offsets>50).tolist()!=list(range(53,START))
            or offsets[START:].max()>.01 or separation.min()<=80
            or nearest(drift,xy[distance<50750]).min()<=50):
        raise ValueError('请复核香港偏航与远处分支的几何位置')
    root = ET.Element('gpx',version='1.1',creator='FR255Pro synthetic',
                      xmlns='http://www.topografix.com/GPX/1/1')
    segment = ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
    for i,(lon,lat) in enumerate(coords):
        pt = ET.SubElement(segment,'trkpt',lat=f'{lat:.10f}',lon=f'{lon:.10f}')
        ET.SubElement(pt,'ele').text = '200'
        ET.SubElement(pt,'time').text = (datetime(2025,1,1)+timedelta(seconds=i)).isoformat()+'Z'
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)


def interval(screen,key,begin,end):
    return [value for ms,value in zip(screen['frame_ms'],screen[key],strict=True)
            if begin*1000<=ms<end*1000]


def checks(tag,screen):
    issues = []
    def states(begin,end):
        return interval(screen,'states',begin,end)
    if any(screen['frame_ms'][i]>=4000 for i in screen['missing_red']):
        issues.append(tag+' 稳定画面缺少定位红点')
    if 'pause' not in states(29,32) or 'off' not in states(69,START):
        issues.append(tag+' 未检出暂停或偏航')
    if 'end' in screen['profile']:
        issues.append(tag+' 误选终点附近路段')
    if 'back' in states(0,RETURN):
        issues.append(tag+' 在正确返回前显示 ON ROUTE')
    if set(states(START+4,RETURN))!={'hold'}:
        issues.append(tag+' 错误路段未持续显示黄色待定提示')
    if 'back' not in states(RETURN+10,RETURN+20):
        issues.append(tag+' 正确返回后未在预期时段显示 ON ROUTE')
    if set(interval(screen,'profile',164,SECONDS))!={'start'}:
        issues.append(tag+' 未稳定恢复去程进度')
    return issues


def classify_shift(row,before,after):
    # 匹配的是相距超过 20 像素的两组地形，不能用来区分同组内的相邻定位。
    if row['shift_px'] is None or row['fraction']<.6:
        return 'unknown'
    delta = np.asarray(row['shift_px'])
    hits = [np.linalg.norm(group-delta,axis=1).min()<=2 for group in (before,after)]
    if hits[0]==hits[1]:
        return 'unknown'
    return 'before' if hits[0] else 'after'


def transition(rows,second):
    """找出连续四帧显示新区域的首帧，保存前一帧的时间以便检查不确定性。"""
    for i in range(1,len(rows)-3):
        if all(r['region']=='after' for r in rows[i:i+4]):
            if (rows[i-1]['region']!='before' or rows[i]['ms']<second*1000 or
                    any(r['region']=='after' for r in rows[:i]) or
                    any(r['region']=='before' for r in rows[i+4:])):
                break
            return dict(last_old_ms=rows[i-1]['ms'],first_new_ms=rows[i]['ms'],
                        elapsed_ms=rows[i]['ms']-second*1000)
    return None


def map_changes(folder,tag,screen,xy):
    from tools.transition_trial import offsets
    base = screenshot(folder,tag,4*20)
    result = {}
    for second in (START,RETURN):
        ids = [i for i,t in enumerate(screen['frame_ms']) if (second-3)*1000<=t<(second+7)*1000]
        images = (screenshot(folder,tag,i) for i in ids)
        rows = []
        for i,row in zip(ids,offsets(base,images),strict=True):
            region = classify_shift(row,xy[second-8:second],xy[second:second+8])
            row.update(frame=i,ms=screen['frame_ms'][i],region=region)
            rows.append(row)
        result[str(second)] = dict(rows=rows,change=transition(rows,second))
    return result


def review(folder,source,screens):
    from tools.activity_fit import reference_points
    data = review_pair(folder,source,screens,tags=TAGS,seconds=SECONDS,plan=PLAN,
                       shots=SHOTS,fps=4,generate=trajectory,validate=checks)
    xy = geometry([point[::-1] for point in reference_points(folder/'far.gpx')])/4
    for tag,run in data['runs'].items():
        run['map_changes'] = map_changes(folder,tag,run['screen'],xy-xy[20])
        for key,window in run['map_changes'].items():
            if window['change'] is None:
                data['issues'].append(f'{tag} 第 {key} 秒附近的底图切换无法确认')
    return data


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--generate',action='store_true')
    parser.add_argument('--source',type=Path,default=Path('build/hk/route.gpx'))
    parser.add_argument('--screens',type=Path)
    parser.add_argument('--html',type=Path)
    args = parser.parse_args()
    if args.generate:
        (args.folder/'far.gpx').write_bytes(trajectory(args.source))
    else:
        data = review(args.folder,args.source,args.screens)
        if args.html:
            from tools.return_guard_report import render_far as render
            if args.html.suffix.lower()!='.html':
                parser.error('需指定 .html 文件')
            args.html.write_text(render(data,args.folder),encoding='utf-8')
        print(json.dumps(data,ensure_ascii=False,indent=2))
        if data['issues']:
            parser.exit(1,'存在待复核项，详见报告。\n')
