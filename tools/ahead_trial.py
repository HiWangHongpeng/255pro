"""用固定香港 GPX 生成弯道输入，核对原尺寸模拟器画面及原厂活动。"""
import argparse
from datetime import datetime,timedelta
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import zlib

import numpy as np
from PIL import Image

from bundle import digest
from maps import tracks
from tools.nav_trials import geometry
from tools.pause_trials import SAMPLE

START = 6700
SECONDS = 84
COMMANDS = {
    'field':dict(start=-400,play=0,lap=13000,pause=26000,resume=35000,stop=84000,save=84400),
    'app':dict(play=0,zoom2=11000,zoom4=23000,eastMode=37000,east=38000,
               northMode=46000,south=47000,back=53000),
}


def reference(path):
    if digest(path)!=SAMPLE:
        raise ValueError('需要香港固定 GPX')
    route = np.asarray(list(tracks(path))[0])
    xy = geometry(route)
    distance = np.r_[0,np.cumsum(np.linalg.norm(np.diff(xy,axis=0),axis=1))]
    return route,xy,distance


def trajectory(path, count=72):
    route,_,distance = reference(path)
    root = ET.Element('gpx',version='1.1',creator='FR255 Pro synthetic',
                      xmlns='http://www.topografix.com/GPX/1/1')
    segment = ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
    for i in range(count):
        lon,lat = (np.interp(START+4*i,distance,col) for col in route.T)
        pt = ET.SubElement(segment,'trkpt',lat=f'{lat:.10f}',lon=f'{lon:.10f}')
        ET.SubElement(pt,'ele').text = '200'
        ET.SubElement(pt,'time').text = (datetime(2025,1,1)+timedelta(seconds=i)).isoformat()+'Z'
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)


def pixels(image):
    """屏幕中心 55×55，避开上方状态、下方黄色剖面游标及倍率文字。"""
    rgb = np.asarray(image)
    if rgb.shape!=(260,260,3):
        raise ValueError('需要 260×260 RGB 采样')
    area = rgb[103:158,103:158]
    yellow = np.all(area==[255,255,0],axis=2)
    return np.argwhere(yellow)[:,::-1]-27


def expected(xy,distance,second,zoom):
    """从原始 GPX 独立插值，返回箭头中心的近似偏移及朝前的单位向量。"""
    mpp = 4/zoom
    at = START+4*second
    meters = [at,at+12*mpp,at+18*mpp]
    origin,base,tip = np.column_stack([np.interp(meters,distance,col) for col in xy.T])
    vector = tip-base
    length = np.linalg.norm(vector)
    if length < 1:
        raise ValueError('参考方向不确定')
    return ((base+tip)*.5-origin)/mpp,vector/length


def compare(ink,offset,direction):
    # V 形尖端比两翼窄。以参考切向划分前后，检查前半宽度是否更小。
    center = ink.mean(axis=0)
    proj = (ink-center)@direction
    side = (ink-center)@np.array([-direction[1],direction[0]])
    front,back = side[proj>0],side[proj<=0]
    return dict(error_px=round(float(np.linalg.norm(center-offset)),2),
                front_narrower=bool(len(front) and len(back) and np.ptp(front)<np.ptp(back)))


def screenshot(folder,target,n):
    raw = zlib.decompress((folder/target/f'{n}.z').read_bytes())
    if len(raw)!=260*260*4:
        raise ValueError('画面不完整')
    return Image.frombytes('RGB',(260,260),raw,'raw','BGRX')


def frame_mode(target,n):
    if n<3 or 70<=n<77:
        return 'transition'
    if n>=77:
        return 'end'
    if target=='field':
        if 28<=n<35:
            return 'pause'
        if n in (26,27,35,36):
            return 'transition'
        return '1x'
    if 40<=n<53:
        return 'pan'
    if n in (11,12,23,24,38,39,53,54):
        return 'transition'
    return '1x' if n<11 else ('2x' if n<23 else '4x')


def read_schedule(path,target,*,plan=None,seconds=SECONDS):
    events = [s.split() for s in path.read_text().splitlines()]
    zero, = [int(r[1]) for r in events if r[0]=='play']
    stamps = [int(t)-zero for key,t,*_ in events if key=='sample']
    actions = {key:int(t)-zero for key,t,*_ in events if key!='sample'}
    if plan is None:
        plan = COMMANDS[target]
    if ([key for key,*_ in events if key!='sample']!=list(plan) or
            any(abs(actions[key]-planned)>500 for key,planned in plan.items())):
        raise ValueError('模拟器操作顺序不符或与计划相差超过 500 毫秒')
    if len(stamps)!=seconds*4 or any(b<a for a,b in zip(stamps,stamps[1:])):
        raise ValueError(f'{path.name} 采样条数不符或时间倒退')
    error,index = max((abs(t-250*i-125),i) for i,t in enumerate(stamps))
    if error>1000:
        raise ValueError(f'{path.name} 采样时间与计划相差超过 1 秒，'
                         f'最大偏差 {error} 毫秒，样本编号 {index}')
    return zero, actions, stamps


def evaluate(folder,target,xy,distance):
    _, actions, stamps = read_schedule(folder/f'{target}.ui',target)
    frames = []
    for n,t in enumerate(stamps[::4]):
        frame = screenshot(folder,target,n)
        ink = pixels(frame)
        mode = frame_mode(target,n)
        row = dict(second=n,ms=t,mode=mode,yellow=len(ink),red=frame.getpixel((130,130))==(255,0,0))
        if len(ink) and mode.endswith('x'):
            offset,unit = expected(xy,distance,n,int(mode[0]))
            row.update(compare(ink,offset,unit))
        frames.append(row)
    summary = {}
    for mode in sorted(set(r['mode'] for r in frames)):
        subset = [r for r in frames if r['mode']==mode]
        info = dict(frames=len(subset),red=sum(r['red'] for r in subset),
                    yellow=sum(r['yellow']>0 for r in subset))
        errors = [r['error_px'] for r in subset if 'error_px' in r]
        if errors:
            info.update(max_error_px=max(errors),front_narrower=sum(r.get('front_narrower',False) for r in subset))
        summary[mode] = info
    return dict(actions_ms=actions,max_sample_gap_ms=max(b-a for a,b in zip(stamps,stamps[1:])),
                summary=summary,frames=frames)


def analyze(folder,source,screens=None):
    from tools.activity_fit import inspect
    from tools.fit_crosscheck import check
    from tools.field_memory import measure
    if (folder/'a.gpx').read_bytes()!=trajectory(source):
        raise ValueError('弯道回放 GPX 与原始路线不符')
    _,xy,distance = reference(source)
    package = json.loads((folder/'build.json').read_text())
    if package['gpx']!=SAMPLE or package['device']!='fr255' or package['scale_m']!=4:
        raise ValueError('测试需要固定的香港地图包')
    data = dict(gpx=digest(folder/'a.gpx'), programs=package['programs'])
    for target in ('field','app'):
        hashes = (folder/f'{target}.sha256').read_text().splitlines()
        if hashes!=[package['programs'][target+'.prg']['sha256']+'  /tmp/f.prg',data['gpx']+'  /tmp/a.gpx']:
            raise ValueError('模拟器内的程序或 GPX 不符')
        data[target] = evaluate(folder,target,xy,distance)
    path = folder/'field.fit'
    fit = inspect(path)
    cross = check(path)
    if cross['issues'] or fit['pauses']!=1 or fit['manual_laps']!=1:
        raise ValueError('未复现原厂暂停和手动分圈')
    data['fit'] = dict(crosscheck=cross,**{k:fit[k] for k in
                       ('crc','timer_s','timer_gps','distance_m','over_5s','position_gaps')})
    data['memory'] = measure(folder,['field'],SECONDS,screens)['field']
    if screens:
        for target,indices in [('app',[7,18,30,44,50,61,81]),('field',[7,21,31,41,61,81])]:
            for n in indices:
                screenshot(folder,target,n).save(screens/f'{target}-{n}.png')
    return data


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--source',type=Path,default=Path('build/hk/route.gpx'))
    parser.add_argument('--generate',action='store_true')
    parser.add_argument('--screens',type=Path)
    args = parser.parse_args()
    if args.generate:
        (args.folder/'a.gpx').write_bytes(trajectory(args.source))
    else:
        print(json.dumps(analyze(args.folder,args.source,args.screens),indent=2,ensure_ascii=False))
