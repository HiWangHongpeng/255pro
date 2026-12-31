"""同一环线，分别从起点出发和向终点接近。距离来自原始 GPX。"""
import argparse
from datetime import datetime, timedelta
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from tools.ahead_trial import reference

SECONDS = 120
PLAN = dict(start=-400,play=0,lap=13000,pause=26000,resume=35000,stop=120000,save=120400)
TAGS = ('out-map','end-map','end-control')
ARRIVAL = 106
SPEED = 5


def trajectories(source):
    route,_,distance = reference(source)
    for name in ('out','end'):
        root = ET.Element('gpx',version='1.1',creator='FR255 Pro synthetic',
                          xmlns='http://www.topografix.com/GPX/1/1')
        segment = ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
        for i in range(SECONDS+8):
            at = i*SPEED if name=='out' else distance[-1]+min(0,i-ARRIVAL)*SPEED
            lon,lat = (np.interp(at,distance,col) for col in route.T)
            pt = ET.SubElement(segment,'trkpt',lat=f'{lat:.10f}',lon=f'{lon:.10f}')
            ET.SubElement(pt,'ele').text = '200'
            ET.SubElement(pt,'time').text = (datetime(2025,1,1)+timedelta(seconds=i)).isoformat()+'Z'
        yield name, ET.tostring(root,encoding='utf-8',xml_declaration=True)


SHOTS = (4,21,31,50,86,94,99,102,105,112,118)


def flag_position(image):
    """找 4×3 格旗面。两边留出旗杆覆盖的列，靠近中心时红点覆盖杆下端。"""
    if image.size!=(260,260) or image.mode!='RGB':
        raise ValueError('需要 260×260 模拟器 RGB 截图')
    a = np.asarray(image)
    # 横向各格 3 像素。先定位形如白、黑、白、黑的完整横截面。
    candidates = set()
    for y in range(67,144):
        row = a[y,:,0].tobytes()
        x = row.find(b'\xff\x00\x00\x00\xff\xff\xff\x00\x00')
        while x>=0:
            if x>=2 and x+9<=260 and np.all(a[y:y+9,x:x+9,:] == CHECKS):
                left = x-2
                anchor = left+12 if left<130 else left
                if left<=117 or left>=130:
                    candidates.add((anchor,y+18))
            x = row.find(b'\xff\x00\x00\x00\xff\xff\xff\x00\x00',x+1)
    if len(candidates)>1:
        raise ValueError('画面存在多个终点旗候选')
    return next(iter(candidates),None)


CHECKS = np.array([[[255 if (x//3+y//3)%2==0 else 0] for x in range(2,11)]
                   for y in range(9)],dtype=np.uint8)


def header(image):
    # 仅比较顶部白色字形。文字含义由人工读图复核，避免由位置反推提示。
    return np.all(np.asarray(image)[33:44,97:163]==255,axis=2)


def frames(folder,tag,times,xy,distance,template,screens,*,seconds=SECONDS,
           offset=None,shots=SHOTS):
    from tools.ahead_trial import screenshot
    flags,near,red = [],[],[]
    for i in range(seconds):
        shot = screenshot(folder,tag,i)
        if shot.getpixel((130,130))==(255,0,0):
            red.append(i)
        if np.array_equal(header(shot),template):
            near.append(i)
        anchor = flag_position(shot)
        if anchor is not None:
            clock = times[4*i]/1000
            delta = min(0,clock-ARRIVAL)*SPEED if offset is None else offset(clock)
            at = distance[-1]+delta
            position = np.array([np.interp(at,distance,col) for col in xy.T])
            expected = 130+(xy[-1]-position)/4
            err = np.linalg.norm(expected-anchor)
            flags.append(dict(second=i,x=anchor[0],y=anchor[1],error_px=round(float(err),2)))
        if screens and i in shots:
            shot.save(screens/f'{tag}-{i}.png')
    return dict(red_count=len(red),missing_red=[i for i in range(seconds) if i not in red],
                near=near,flags=flags,screens_ms={str(i):times[4*i] for i in shots})


def screen_issues(tag,result,*,seconds=SECONDS,near_until=SECONDS):
    issues = []
    if any(i>=4 for i in result['missing_red']):
        issues.append(f'{tag} 稳定画面缺少中心定位点')
    near,flags = result['near'],result['flags']
    if tag=='out-map':
        if near or flags:
            issues.append('出发时误显示终点旗或接近终点')
        return issues
    if not near or min(near)<ARRIVAL-5 or not set(range(ARRIVAL+4,near_until))<=set(near):
        issues.append('接近终点字样过早出现或抵达后未稳定显示')
    if not set(range(82,seconds))<={r['second'] for r in flags}:
        issues.append('最后 120 米及抵达后未持续检出终点旗')
    if any(f['second']<ARRIVAL-51 or f['error_px']>6 for f in flags):
        issues.append('旗杆位置与按原始 GPX 计算的位置相差超过 6 像素或显示过早')
    return issues


def review(folder,source,screens=None):
    return compare_runs(folder,source,screens,trajectories,TAGS,PLAN,SECONDS,
                        frames,screen_issues)


def recorded_run(folder,tag,plan,seconds,issues,*,include_end=False):
    """核实同一套起播、手动圈、暂停与保存操作及对应的回放输入。"""
    import re
    from bundle import digest
    from tools.activity_fit import inspect
    from tools.ahead_trial import read_schedule
    from tools.fit_crosscheck import check
    from tools.outdoor import compare_clocks
    from tools.lap_clock_trial import observations

    base = folder/tag
    gpx = folder/(tag.split('-')[0]+'.gpx')
    files = base.with_suffix('.sha256').read_text().splitlines()
    if (len(files)!=2 or not re.fullmatch(r'[0-9a-f]{64}  /tmp/f\.prg',files[0])
            or files[1]!=digest(gpx)+'  /tmp/a.gpx'):
        raise ValueError('容器内程序或回放输入不符')
    start,actions,times = read_schedule(base.with_suffix('.ui'),'field',plan=plan,seconds=seconds)
    path = base.with_suffix('.fit')
    decoded = check(path)
    # 除出发组外用合成 GPX 两端对照，不能当作独立的真机完成证据。
    target = None if tag.startswith('out-') else gpx
    fit = inspect(path,markers=target,replay=gpx)
    ops,clocks = compare_clocks(observations(actions),fit)
    if (decoded['issues'] or fit['timeline']['issues'] or fit['duration_sources']['issues']
            or decoded['pauses']!=int('pause' in plan) or decoded['laps']!=2
            or ops['extra'] or ops['missing'] or ops.get('order_conflicts')
            or not all(fit['lap_check'][k] for k in ('count_ok','ordered','distance_m_ok','timer_s_ok'))):
        issues.append(f'{tag} 事件、圈次或解码待复核')
    if clocks['outside_tolerance']:
        issues.append(f'{tag} 活动时长与按键记录相差超过 2 秒')
    if fit['over_5s']:
        issues.append(f"{tag} 有 {fit['over_5s']} 个超过 5 秒的定位间隔")
    if fit['replay']['outside'] or fit['replay']['over_30m']:
        issues.append(f'{tag} 轨迹与输入时间轴不符')
    if target and (not fit['ends_ok'] or fit['marker_exceeded'].get('lap_to_marker_m',True)):
        issues.append(f'{tag} 首末定位或末圈终点缺失或距输入端点超过 30 米')
    gap = fit['finish']['lap_to_session_m']
    if gap is None or gap>30:
        issues.append(f'{tag} 活动摘要和末圈终点缺失或相距超过 30 米')
    run = dict(program=files[0][:64],gpx=digest(gpx),actions_ms=actions,decoded=decoded,
               operations=ops,clocks=clocks,fit={k:fit[k] for k in (
                   'crc','distance_m','timer_gps','max_gap_s','over_5s','position_gaps',
                   'lap_check','lap_positions','finish','first_m','last_m','replay') if k in fit})
    if include_end:
        for key in ('end_trace','marker_exceeded','ends_ok'):
            if key in fit:
                run['fit'][key] = fit[key]
    return start,times,run


def compare_runs(folder,source,screens,generate,tags,plan,seconds,read_frames,check_frames):
    """对照同一香港环线上的整页地图字段和纯计时字段。"""
    from bundle import digest
    from PIL import Image
    from tools.field_memory import measure

    if screens:
        screens.mkdir(parents=True,exist_ok=True)
    _,xy,distance = reference(source)
    for name,data in generate(source):
        if (folder/f'{name}.gpx').read_bytes()!=data:
            raise ValueError('回放路线与固定香港轨迹不符')
    path = Path('docs/measurements/arrival/near-reference.png')
    if digest(path)!='0c08ad96000e1cc0eebb7dc0657e66e311d90cc4efeb50eea0829df0549e2d0f':
        raise ValueError('接近终点参考图已改变')
    with Image.open(path) as reference_image:
        template = header(reference_image)
    issues,starts,runs = [],[],{}
    for tag in tags:
        start,times,run = recorded_run(folder,tag,plan,seconds,issues)
        starts.append(start)
        if tag.endswith('-map'):
            run['screen'] = read_frames(folder,tag,times,xy,distance,template,screens)
            issues.extend(check_frames(tag,run['screen']))
        runs[tag] = run
    skew = max(starts)-min(starts)
    maps = {r['program'] for k,r in runs.items() if k.endswith('-map')}
    controls = {r['program'] for k,r in runs.items() if k.endswith('-control')}
    if (skew>250 or len(maps)!=1 or len(controls)!=1 or maps==controls
            or len({run['decoded']['sha256'] for run in runs.values()})!=len(tags)):
        raise ValueError('起播不同步、程序分组不符或活动文件重复')
    memory = measure(folder,tags,seconds,screens)
    for tag,result in memory.items():
        if result['unknown']:
            issues.append(f'{tag} 含未核对的内存读数')
    return dict(skew_ms=skew,loop_gap_m=round(float(np.linalg.norm(xy[0]-xy[-1])),2),
                runs=runs,memory=memory,issues=issues)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--source',type=Path,default=Path('build/hk/route.gpx'))
    parser.add_argument('--generate',action='store_true')
    parser.add_argument('--screens',type=Path)
    parser.add_argument('--html',type=Path)
    args = parser.parse_args()
    if args.html and args.html.suffix.lower()!='.html':
        parser.error('请使用 .html 文件名')
    if args.generate:
        for name,data in trajectories(args.source):
            (args.folder/f'{name}.gpx').write_bytes(data)
    else:
        result = review(args.folder,args.source,args.screens)
        if args.html:
            from tools.arrival_report import render
            args.html.write_text(render(args.folder,result),encoding='utf-8')
        print(json.dumps(result,ensure_ascii=False,indent=2))
        if result['issues']:
            parser.exit(1,'存在待复核项，详见报告。\n')
