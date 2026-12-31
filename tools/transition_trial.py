"""同一位置停留后跳转与匀速移到该点。比较普通地图和计时字段的 FIT。"""
import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from tools.return_guard_trial import PLAN,SECONDS,trajectory

TAGS = ('jump-map','ramp-map','jump-control','ramp-control')
LEFT,RIGHT = 56,76


def interpolate(raw):
    """保留原 GPX 的点数、海拔、时刻和两端，只对区间内部的经纬度作线性插值。"""
    ns = 'http://www.topografix.com/GPX/1/1'
    root = ET.fromstring(raw)
    pts = root.findall('.//{*}trkseg/{*}trkpt')
    for key in ('lon','lat'):
        a,b = (float(pts[i].get(key)) for i in (LEFT,RIGHT))
        for i in range(LEFT+1,RIGHT):
            v = a+(b-a)*(i-LEFT)/(RIGHT-LEFT)
            pts[i].set(key,f'{v:.10f}')
    # 保留原有默认命名空间，避免 GPX 阅读器不支持前缀。
    for elem in root.iter():
        elem.tag = elem.tag.removeprefix('{'+ns+'}')
    root.set('xmlns',ns)
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)


def inputs(source):
    jump = trajectory(source)
    return {'jump':jump,'ramp':interpolate(jump)}


SHOTS = (20,53,58,61,66,71,75,77,79,90,113)
FIRST,LAST = 52,80


def ink(image):
    """提取当前缩放下规划路线、山径和等高线，避开动态文字和白色剖面。"""
    import numpy as np
    if image.mode!='RGB' or image.size!=(260,260):
        raise ValueError('需要原始 260×260 RGB 图像')
    rgb = np.asarray(image)
    return ((rgb[:,:,0]==0)&(rgb[:,:,1]==255)&((rgb[:,:,2]==255)|(rgb[:,:,2]==0))
            | np.all(rgb==[170,85,0],axis=2))


def offsets(reference,images):
    """以第 20 帧为参照，搜索 ±24 像素内的最大重合。输出位置相对位移，方向与底图相反。"""
    import numpy as np
    base = ink(reference)
    base[:58] = base[200:] = False
    base[:,:40] = base[:,220:] = False
    n = int(base.sum())
    if n<200:
        raise ValueError('参考画面缺少足够的地图线条')
    freq = np.fft.rfft2(base)
    for im in images:
        corr = np.fft.irfft2(freq*np.fft.rfft2(ink(im)).conjugate(),s=base.shape,axes=(0,1))
        scores = np.rint(np.fft.fftshift(corr)[106:155,106:155]).astype(int)
        top = int(scores.max())
        yy,xx = np.nonzero(scores==top)
        yield dict(shift_px=[int(xx[0])-24,int(yy[0])-24] if len(xx)==1 else None,
                   fraction=round(top/n,4))


def frames(folder,tag,times,route,screens):
    from tools.ahead_trial import screenshot
    from tools.nav_trials import geometry
    import numpy as np

    xy = geometry([p[::-1] for p in route])/4
    images = [screenshot(folder,tag,i) for i in range(SECONDS)]
    red = [i for i,im in enumerate(images) if im.getpixel((130,130))==(255,0,0)]
    track = []
    if tag.endswith('-map'):
        # 20 秒时已经在起始点停留约 8 秒。窗口足够覆盖两轨迹的极值。
        for i,row in enumerate(offsets(images[20],images[FIRST:LAST+1]),FIRST):
            if row['shift_px'] is not None:
                row['error_px'] = [round(float(np.linalg.norm(xy[i-k]-xy[20]-row['shift_px'])),2)
                                   for k in range(3)]
            row.update(second=i,ms=times[4*i])
            track.append(row)
    if screens:
        for i in SHOTS:
            images[i].save(screens/f'{tag}-{i}.png')
    return dict(red=red,track=track,screens_ms={str(i):times[4*i] for i in SHOTS})


def source_window(rows):
    """按 GPX 点号复查窗口。不能因 FIT 记录比输入晚一秒就把它算成少一个点。"""
    return [row for row in rows if any(LEFT<=i<=RIGHT+1 for i in row['candidates'])]


def section(path,route,run):
    """同一 FIT 时间窗内逐条列位置，另保留完整长间隔。两条时间轴互不改写。"""
    from tools.replay_gaps import report
    result = report(path,route,sequence=True,steps=True)
    if result['fit_sha256']!=run['decoded']['sha256'] or result['timer_gps']!=run['fit']['timer_gps']:
        raise ValueError('两次复核的 FIT 或定位数量不一致')
    rows = [r.copy() for r in result['candidate_rows'] if LEFT<=r['elapsed_s']<=RIGHT+1]
    gaps = [g for g in result['gaps'] if g['start_s']<RIGHT+1 and g['end_s']>LEFT]
    from tools.activity_fit import read_activity,timed_records
    _,messages,_,windows = read_activity(path,compact=True)
    records = timed_records((m for m in messages if m.name=='record'),windows)
    fixes = [m for m in records if m.position_lat is not None and m.position_long is not None
             and LEFT<=(m.timestamp-windows[0][0])/1000<=RIGHT+1]
    for row,m in zip(rows,fixes,strict=True):
        if row['elapsed_s']!=(m.timestamp-windows[0][0])/1000:
            raise ValueError('FIT 回放匹配时刻不符')
        row['south_px'] = round((route[20][0]-m.position_lat)*111320/4,3)
    expected = [round((route[20][0]-route[i][0])*111320/4,3) for i in range(FIRST,LAST+1)]
    return dict(fixes=rows,gaps=gaps,input_south_px=expected,
                by_input=source_window(result['candidate_rows']))


def assess(tag,screen):
    issues = []
    if tag.endswith('-map'):
        if not set(range(4,SECONDS)).issubset(screen['red']):
            issues.append(tag+' 稳定画面缺少定位红点')
        track = screen['track']
        if any(r['shift_px'] is None or r['fraction']<.7 for r in track):
            issues.append(tag+' 底图位移匹配不足')
        if any(not r.get('error_px') or min(r['error_px'])>2 for r in track):
            issues.append(tag+' 屏幕与最近三个输入位置均相差超过 2 像素或无法匹配')
    elif screen['red']:
        issues.append(tag+' 计时对照出现红点')
    return issues


def review(folder,source,screens=None):
    from tools.arrival_trial import recorded_run
    from tools.field_memory import measure
    from tools.replay_gaps import playback
    if screens:
        screens.mkdir(parents=True,exist_ok=True)
    routes = {}
    for key,raw in inputs(source).items():
        path = folder/(key+'.gpx')
        if path.read_bytes()!=raw:
            raise ValueError('回放 GPX 与预设输入不符')
        routes[key] = playback(path)
    issues,starts,runs,programs = [],[],{},{}
    for tag in TAGS:
        kind,field = tag.split('-')
        start,times,run = recorded_run(folder,tag,PLAN,SECONDS,issues)
        if programs.setdefault(field,run['program'])!=run['program']:
            raise ValueError('同组字段程序不一致')
        starts.append(start)
        run['segment'] = section(folder/(tag+'.fit'),routes[kind],run)
        run['screen'] = frames(folder,tag,times,routes[kind],screens)
        issues.extend(assess(tag,run['screen']))
        if any(not run['decoded'][k]['positive'] for k in ('heart_rate','cadence')):
            issues.append(tag+' 缺少有效心率或步频')
        runs[tag] = run
    skew = max(starts)-min(starts)
    if (skew>250 or programs['map']==programs['control'] or
            len({r['decoded']['sha256'] for r in runs.values()})!=len(TAGS)):
        raise ValueError('起播不同步、程序或活动文件重复')
    memory = measure(folder,TAGS,SECONDS,screens)
    for tag,result in memory.items():
        if result['unknown']:
            issues.append(tag+' 含未核对的内存读数')
    return dict(skew_ms=skew,runs=runs,memory=memory,issues=issues)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--source',type=Path,default=Path('build/hk/route.gpx'))
    parser.add_argument('--generate',action='store_true')
    parser.add_argument('--screens',type=Path)
    parser.add_argument('--html',type=Path)
    args = parser.parse_args()
    if args.generate:
        for key,raw in inputs(args.source).items():
            (args.folder/(key+'.gpx')).write_bytes(raw)
    else:
        data = review(args.folder,args.source,args.screens)
        if args.html:
            if args.html.suffix.lower()!=".html":
                parser.error("请使用 .html 文件名")
            from tools.transition_report import render
            args.html.write_text(render(data,args.folder),encoding='utf-8')
        print(json.dumps(data,ensure_ascii=False,indent=2))
        if data['issues']:
            parser.exit(1,'存在待复核项，详见报告。\n')
