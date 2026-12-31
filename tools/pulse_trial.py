"""同一偏航位置两次往返，第一次在确认偏航前暂停。"""
import argparse
from datetime import datetime,timedelta
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from tools.ahead_trial import reference
from tools.nav_trials import choose,nearest

SECONDS = 163
PLAN = dict(start=-400,play=0,lap=13000,pause=26000,resume=35000,
            stop=SECONDS*1000,save=SECONDS*1000+400)
TAGS = ('pulse-map','pulse-probe','pulse-control')
SHOTS = (21,30,45,56,72,85,113,125,144,156)


def offset(t):
    # 第 17 和 105 秒达到 51 米，首次返回 24 米为第 71 和 142 秒。
    return 3*max(0,min(t,24,79-t),min(t-88,24,150-t))


def trajectory(source):
    route,xy,_ = reference(source)
    _,_,x,y,nx,ny = choose(xy)[0]
    center = (route.max(axis=0)+route.min(axis=0))/2
    scale = [111320*math.cos(math.radians(center[1])),-111320]
    distances = np.asarray([offset(t) for t in range(SECONDS+8)])
    pts = [x,y]+distances[:,None]*[nx,ny]
    if not np.allclose(nearest(pts,xy),distances,atol=.01):
        raise ValueError('偏移段与香港原始 GPX 的最短距离不符')
    root = ET.Element('gpx',version='1.1',creator='FR255 Pro synthetic',
                      xmlns='http://www.topografix.com/GPX/1/1')
    segment = ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
    for t,(lon,lat) in enumerate(pts/scale+center):
        pt = ET.SubElement(segment,'trkpt',lat=f'{lat:.10f}',lon=f'{lon:.10f}')
        ET.SubElement(pt,'ele').text = '200'
        ET.SubElement(pt,'time').text = (datetime(2025,1,1)+timedelta(seconds=t)).isoformat()+'Z'
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)


def state_changes(text):
    """按有效定位序号关联状态、振动开关判断和 API 调用。"""
    from collections import defaultdict
    samples,changes = [],[]
    pulses = defaultdict(list)
    for line in text.splitlines():
        if line.startswith('HAPTIC59,'):
            _,seq,key,value = line.split(',')
            pulses[int(seq)].append((key,int(value)))
        elif line.startswith('STATE59,'):
            _,seq,t,state,waiting,paused,since,off,returned = line.split(',')
            if (int(seq)!=len(samples)+1 or (samples and int(t)<samples[-1]['t'])
                    or any(k not in ('0','1') for k in (waiting,paused,off))):
                raise ValueError('诊断定位序号、时间或状态异常')
            samples.append(dict(seq=int(seq),t=int(t),state=state,waiting=waiting=='1',
                                paused=paused=='1',since=int(since),off=off=='1',returned=int(returned)))
    if not samples or 'ERROR: MAP OFF' in text:
        raise ValueError('缺少有效定位诊断或发生地图异常')
    # 交叉核对字段原有的定位、导航、暂停日志，拒绝错配到其他回调的诊断。
    lines = text.splitlines()
    if any(line.startswith('FIX19,') for line in lines):
        times = [int(line.split(',')[1]) for line in lines if line.startswith('FIX19,') and line.endswith(',1')]
        states = [(int(line.split(',')[1]),int(line.split(',')[-1])) for line in lines if line.startswith('NAV25,')]
        holds = [int(line.split(',')[1]) for line in lines if line.startswith('HOLD35,')]
        if (times!=[r['t'] for r in samples] or states!=[(r['seq'],r['off']) for r in samples]
                or holds!=[r['seq'] for r in samples if r['paused']]):
            raise ValueError('定位、偏航和暂停日志与振动诊断不对应')
    first = samples[0]['t']
    previous = False
    issues = []
    for i,row in enumerate(samples):
        if row['off']!=previous:
            previous = row['off']
            start = samples[i-1]['since'] if i else -1
            # 解除时间由导航对象给出。偏航时间用进入 compute 的时刻估算。
            stamp = row['t'] if previous else row['returned']
            duration = None if start<0 else stamp-start
            minimum = 15000 if previous else 10000
            if (row['paused'] or row['waiting'] or row['state']!='3' or
                    duration is None or not minimum<=duration<=minimum+5000):
                issues.append('诊断字段的偏航或返回确认时长需复核')
            if previous:
                events = pulses.pop(row['seq'],[])
                if events==[('allowed',0)]:
                    status = 'silent'
                elif events==[('allowed',1),('call',1),('returned',1)]:
                    status = 'returned'
                else:
                    status = 'unconfirmed'
                    issues.append('振动设置、请求或返回记录异常')
            else:
                status = None
            changes.append(dict(seq=row['seq'],elapsed_ms=row['t']-first,off=previous,
                                confirmation_ms=duration,vibration=status))
    if pulses:
        issues.append('未确认新的偏航时出现振动记录')
    if [r['off'] for r in changes]!=[True,False,True,False]:
        issues.append('未观察到两次完整偏航和返回')
    # STOPPED 和 PAUSED 都冻结导航，只有 PAUSED 对应分圈后的中途暂停。
    paused = [r for r in samples if r['state']=='2']
    stopped = [r for r in samples if r['state']=='1']
    if (not paused or any((r['state'] in ('1','2'))!=r['paused'] for r in samples)
            or any(r['since']!=-1 for r in paused+stopped)
            or (changes and paused[-1]['seq']>=changes[0]['seq'])
            or (changes and stopped and stopped[0]['seq']<=changes[-1]['seq'])):
        issues.append('暂停期间的确认计时需复核')
    waiting = [r['seq'] for r in samples if r['waiting']]
    if any((r['state']=='0')!=r['waiting'] or
           (r['waiting'] and (r['paused'] or r['off'] or r['since']!=-1 or r['returned']!=-1))
           for r in samples):
        issues.append('等待原厂计时期间导航状态未清空或计时标志不符')
    return dict(valid=len(samples),paused=len(paused),stopped=len(stopped),
                waiting=waiting,changes=changes,issues=issues)


def running_times(text):
    """仅用于已核对定位、导航和绘制一一对应的日志。剔除暂停和预览。"""
    active = set()
    times = []
    for line in text.splitlines():
        if line.startswith('STATE59,'):
            _,seq,_,state,waiting,paused,*_ = line.split(',')
            if (state,waiting,paused)==('3','0','0'):
                active.add(int(seq))
        elif line.startswith('FR08,'):
            _,_,seq,elapsed,*_ = line.split(',')
            if int(elapsed)>=0 and int(seq) in active:
                times.append(int(elapsed))
                active.remove(int(seq))
    if active or not times:
        raise ValueError('计时期间缺少对应的绘制记录')
    times.sort()
    return dict(fixes=len(times),p95_ms=times[math.ceil(len(times)*.95)-1],max_ms=times[-1])


def mask(image,colour):
    data = np.asarray(image)
    return np.all(data[33:44,96:164,:3]==colour,axis=2)


def templates():
    from PIL import Image
    from bundle import digest
    root = Path('docs/measurements')
    pause = root/'ram/calibration.png'
    back = root/'rejoin/100.png'
    off = root/'rejoin/95.png'
    if (digest(off)!='dcdedec0458ed5a6f085954cc7a7d22b837efe9d658ce55b780e79df51086430' or
            digest(pause)!='14aaf6dcd53fb52661a334dfd11cda6d36829380e75181a2cf8f598c51d8e18f' or
            digest(back)!='354b8bfdaa2407abe5791ae40ef9391f5a63d0c59a6f357cfdb15b4948f7743d'):
        raise ValueError('偏航试验对照图改变，需重新人工核对')
    with Image.open(off) as c:
        prefix = np.asarray(c.convert('RGB'))[184+33:184+44,80+94:80+118]
        off_mask = np.all(prefix==[255,170,0],axis=2)
    with Image.open(pause) as a, Image.open(back) as b:
        return mask(a.convert('RGB'),[255,170,0]),mask(b.convert('RGB').crop((80,184,340,444)),255),off_mask


def label(image,paused,returned,off_mask):
    yellow = mask(image,[255,170,0])
    if np.array_equal(yellow,paused):
        return 'pause'
    # OFF 后的距离与方位会改变整行居中位置。READY 也是黄色。
    band = np.all(np.asarray(image)[33:44,60:200,:3]==[255,170,0],axis=2)
    x = np.flatnonzero(band.any(axis=0))
    if len(x) and np.array_equal(band[:,x[0]:x[0]+off_mask.shape[1]],off_mask):
        return 'off'
    if np.array_equal(mask(image,255),returned):
        return 'back'
    return 'other'


def frames(folder,tag,times,screens):
    from tools.ahead_trial import screenshot
    from tools.lap_clock_trial import windows
    masks = templates()
    flags,missing = [],[]
    for i in range(SECONDS):
        shot = screenshot(folder,tag,i)
        flags.append(label(shot,*masks))
        if shot.getpixel((130,130))!=(255,0,0):
            missing.append(i)
        if screens and i in SHOTS:
            shot.save(screens/f'{tag}-{i}.png')
    result = dict(missing_red=missing,screens_ms={str(i):times[4*i] for i in SHOTS})
    for key in ('pause','off','back'):
        result[key] = windows([v==key for v in flags],times[::4])
    return result


def screen_issues(tag,screen):
    issues = []
    if any(i>3 for i in screen['missing_red']):
        issues.append(tag+' 稳定画面缺少中心红点')
    for key,expected in [('pause',[26]),('off',[50,120]),('back',[81,152])]:
        spans = screen[key]
        if len(spans)!=len(expected) or any(
                not start<=r['entry_ms'][1]/1000<=start+5 for r,start in zip(spans,expected)):
            issues.append(f'{tag} {key} 画面次数或首次检出时刻不在计划范围')
    return issues


def review(folder,source,screens):
    from tools.arrival_trial import recorded_run
    from tools.field_memory import measure
    if (folder/'pulse.gpx').read_bytes()!=trajectory(source):
        raise ValueError('偏航回放与参考输入不同')
    if screens:
        screens.mkdir(parents=True,exist_ok=True)
    starts,runs,issues = [],{},[]
    for tag in TAGS:
        start,times,run = recorded_run(folder,tag,PLAN,SECONDS,issues)
        starts.append(start)
        if any(not run['decoded'][k]['positive'] for k in ('heart_rate','cadence')):
            issues.append(tag+' 缺少有效心率或步频')
        if tag!='pulse-control':
            run['screen'] = frames(folder,tag,times,screens)
            issues.extend(screen_issues(tag,run['screen']))
        runs[tag] = run
    skew = max(starts)-min(starts)
    if (skew>250 or len({r['program'] for r in runs.values()})!=3 or
            len({r['decoded']['sha256'] for r in runs.values()})!=3):
        raise ValueError('起播不同步或程序与活动文件重复')
    from tools.edge_trial import profile_stats
    log = (folder/'pulse-probe.log').read_text()
    trace = state_changes(log)
    issues.extend(trace['issues'])
    try:
        performance = profile_stats(log,trace['valid'],trace['waiting'])
        performance['running'] = running_times(log)
    except ValueError as error:
        issues.append('诊断性能未核实，'+str(error))
        performance = None
    if performance and (not performance['within_memory'] or not performance['enough_samples']
                        or performance['callback']['p95_ms']>2000 or performance['running']['fixes']<100
                        or performance['running']['p95_ms']>2000):
        issues.append('诊断字段采样数量、内存或绘制延迟未达到目标')
    memory = measure(folder,TAGS,SECONDS,screens)
    for tag,result in memory.items():
        if result['unknown']:
            issues.append(tag+' 含未核对的内存读数')
    return dict(skew_ms=skew,runs=runs,trace=trace,performance=performance,memory=memory,issues=issues)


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
        (args.folder/'pulse.gpx').write_bytes(trajectory(args.source))
    else:
        result = review(args.folder,args.source,args.screens)
        if args.html:
            from tools.pulse_report import render
            args.html.write_text(render(args.folder,result,TAGS,SHOTS),encoding='utf-8')
        print(json.dumps(result,ensure_ascii=False,indent=2))
        if result['issues']:
            parser.exit(1,'存在待复核项，详见报告。\n')
