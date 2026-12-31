"""已偏航的字段落到近邻路段，之后返回有效进度。两组均为普通地图字段。"""
import argparse
from datetime import datetime,timedelta
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from tools.ahead_trial import reference,screenshot
from tools.drift_trial import PLAN,SECONDS,marker,stored_drift
from tools.nav_trials import nearest
from tools.pulse_trial import label,mask,templates

TAGS = ('return-old','return-new')
SHOTS = (10,30,73,82,89,96,105,113,118)


def trajectory(source):
    route,xy,distance = reference(source)
    t = np.arange(SECONDS+8)
    # 从 351 米走到 375 米，手动圈、暂停与恢复后再向南移动。
    along = np.minimum(351+2*t,375)
    along[76:99] = 51320+2*(5-np.abs(np.arange(23)%10-5))
    along[99:] = 377+2*(t[99:]-99)
    coords = np.stack([np.interp(along,distance,v) for v in route.T],axis=1)
    south = np.zeros(len(t))
    south[36:76] = np.minimum(60,3*(t[36:76]-36))
    coords[:,1] -= south/111320
    scale = [111320*np.cos(np.radians((route[:,1].max()+route[:,1].min())/2)),-111320]
    points = (coords-(route.max(axis=0)+route.min(axis=0))/2)*scale
    offsets = nearest(points,xy)
    if np.flatnonzero(offsets>50).tolist()!=list(range(53,76)) or offsets[76:].max()>.01:
        raise ValueError('请复核香港偏移点到原始路线的距离')
    root = ET.Element('gpx',version='1.1',creator='FR255Pro synthetic',
                      xmlns='http://www.topografix.com/GPX/1/1')
    segment = ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
    for i,(lon,lat) in enumerate(coords):
        pt = ET.SubElement(segment,'trkpt',lat=f'{lat:.10f}',lon=f'{lon:.10f}')
        ET.SubElement(pt,'ele').text = '200'
        ET.SubElement(pt,'time').text = (datetime(2025,1,1)+timedelta(seconds=i)).isoformat()+'Z'
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)


def question():
    from bundle import digest
    from PIL import Image
    path = Path('docs/measurements/drift/drift-new-78.png')
    if digest(path)!='a57d47fa322cfb5ec9db47ae2169938e5f33a16099a098a152e7fdac1a14b265':
        raise ValueError('路线待定文字对照图已变更')
    with Image.open(path) as img:
        return mask(img,255)


def state(image,standard,unsure):
    if np.array_equal(mask(image,[255,170,0]),unsure):
        return 'hold'
    if np.array_equal(mask(image,255),unsure):
        return 'unsure'
    return label(image,*standard)


def frames(folder,tag,times,screens,*,seconds,shots,fps):
    standard,unsure = templates(),question()
    states,missing,profile = [],[],[]
    for i in range(seconds*fps):
        img = screenshot(folder,tag,i)
        states.append(state(img,standard,unsure))
        profile.append(marker(img))
        if img.getpixel((130,130))!=(255,0,0):
            missing.append(i)
        if screens and i%fps==0 and i//fps in shots:
            img.save(screens/f'{tag}-{i//fps}.png')
    return dict(states=states,profile=profile,missing_red=missing,frame_ms=times[::4//fps],
                screens_ms={str(i):times[4*i] for i in shots})


def checks(tag,screen):
    issues = []
    states = screen['states']
    if any(i>3 for i in screen['missing_red']):
        issues.append(tag+' 稳定画面缺少定位红点')
    if states[30]!='pause' or 'off' not in states[69:76]:
        issues.append(tag+' 未检出暂停或偏航')
    if 'end' in screen['profile'] or 'start' not in screen['profile'][114:]:
        issues.append(tag+' 误选终点或未恢复去程进度')
    if 'back' in states[:99]:
        issues.append(tag+' 在正确返回前显示 ON ROUTE')
    if 'back' not in states[109:116]:
        issues.append(tag+' 正确返回后未在预期时段显示 ON ROUTE')
    if tag=='return-new' and any(v!='hold' for v in states[80:99]):
        issues.append(tag+' 错误路段未持续显示黄色待定提示')
    return issues


def review_pair(folder,source,screens,*,tags,seconds,plan,shots,fps,generate,validate):
    """对照两版字段。两组以相同频率留存截图，按键日志与内存均按 4 Hz 采样。"""
    name = tags[0].split('-')[0]+'.gpx'
    if fps not in (1,4):
        raise ValueError('仅支持每秒一帧或四帧')
    from tools.arrival_trial import recorded_run
    from tools.field_memory import measure
    if (folder/name).read_bytes()!=generate(source):
        raise ValueError('回放输入与预设路线不符')
    if screens:
        screens.mkdir(parents=True,exist_ok=True)
    starts,runs,issues = [],{},[]
    for tag in tags:
        start,times,run = recorded_run(folder,tag,plan,seconds,issues)
        starts.append(start)
        run['screen'] = frames(folder,tag,times,screens,seconds=seconds,shots=shots,fps=fps)
        issues.extend(validate(tag,run['screen']))
        if any(not run['decoded'][k]['positive'] for k in ('heart_rate','cadence')):
            issues.append(tag+' 缺少有效心率或步频')
        run['stored_drift_s'] = stored_drift(folder,tag,name,76)
        runs[tag] = run
    skew = max(starts)-min(starts)
    if (skew>250 or len({r['program'] for r in runs.values()})!=2 or
            len({r['decoded']['sha256'] for r in runs.values()})!=2):
        raise ValueError('起播不同步或程序与活动文件重复')
    memory = measure(folder,tags,seconds,screens)
    for tag,result in memory.items():
        if result['unknown']:
            issues.append(tag+' 含未核对的内存读数')
    return dict(skew_ms=skew,runs=runs,memory=memory,issues=issues)


def review(folder,source,screens):
    return review_pair(folder,source,screens,tags=TAGS,seconds=SECONDS,plan=PLAN,
                       shots=SHOTS,fps=1,generate=trajectory,validate=checks)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--generate',action='store_true')
    parser.add_argument('--source',type=Path,default=Path('build/hk/route.gpx'))
    parser.add_argument('--screens',type=Path)
    parser.add_argument('--html',type=Path)
    args = parser.parse_args()
    if args.generate:
        (args.folder/'return.gpx').write_bytes(trajectory(args.source))
    else:
        data = review(args.folder,args.source,args.screens)
        if args.html:
            from tools.return_guard_report import render
            if args.html.suffix.lower()!='.html':
                parser.error('请使用 .html 文件名')
            args.html.write_text(render(data,args.folder),encoding='utf-8')
        print(json.dumps(data,ensure_ascii=False,indent=2))
        if data['issues']:
            parser.exit(1,'存在待复核项，详见报告。\n')
