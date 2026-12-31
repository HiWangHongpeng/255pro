"""十圈短回放。每圈比较操作表、FIT 整秒事件和毫秒级摘要。"""
import argparse
import json
from pathlib import Path

from tools.ahead_trial import trajectory
from tools.lap_clock import STOP, commands
from tools.meter_trial import POINTS


TAGS = ('laps-map','laps-control')
PLAN = dict(start=-400,play=0)
PLAN.update((name,round(at*1000)) for at,name in commands())
PLAN.update(stop=STOP*1000,save=STOP*1000+400)


def observations(actions):
    return [dict(kind='manual' if key.startswith('lap') else key.rstrip('0123456789'),
                 at_s=(actions[key]-actions['start'])/1000)
            for key in actions if key not in ('start','play','save')]


def windows(visible, stamps):
    """假定两个相邻样本间最多一次变化。边缘未采全时不外推。"""
    if len(visible)!=len(stamps) or visible[0] or visible[-1]:
        raise ValueError('暂停画面窗口不完整')
    start = None
    result = []
    for i,flag in enumerate(visible):
        if flag and start is None:
            start = i
        if not flag and start is not None:
            result.append(dict(first=start,last=i-1,
                               entry_ms=stamps[start-1:start+1],exit_ms=stamps[i-1:i+1],
                               min_ms=stamps[i-1]-stamps[start],max_ms=stamps[i]-stamps[start-1]))
            start = None
    return result


def screen(folder, tag, stamps):
    from PIL import Image
    from tools.meter_trial import template
    from tools.ahead_trial import screenshot

    template()  # 复用既有校准图的完整性检查
    box = (104,33,156,44)
    with Image.open('docs/measurements/ram/calibration.png') as reference:
        label = reference.crop(box).tobytes()
    visible, red = [], []
    for i in range(len(stamps)):
        image = screenshot(folder,tag,i)
        visible.append(image.crop(box).tobytes()==label)
        red.append(int(image.getpixel((130,130))==(255,0,0)))
    rows = (folder/f'{tag}.ui').read_text().splitlines()
    if red != [int(s.split()[2]) for s in rows if s.startswith('sample ')]:
        raise ValueError('中心像素与采集记录不一致')
    return dict(samples=len(stamps),center_red=sum(red),
                max_gap_ms=max(b-a for a,b in zip(stamps,stamps[1:])),
                paused=windows(visible,stamps))


def review(folder, data):
    import re
    from bundle import digest
    from tools.ahead_trial import read_schedule
    from tools.activity_fit import inspect
    from tools.lap_clock import compare_laps
    from tools.outdoor import compare_clocks
    from tools.replay_gaps import playback
    from tools.stationary import recording

    source = folder/'laps.gpx'
    if source.read_bytes()!=data:
        raise ValueError('输入与计划轨迹不同')
    route = playback(source)
    runs, starts, issues = {}, [], []
    labels = dict(paused_s='累计暂停',elapsed_s='经过时间',timer_s='净计时')
    for tag,field in zip(TAGS,('地图','纯计时'),strict=True):
        base = folder/tag
        files = base.with_suffix('.sha256').read_text().splitlines()
        if (len(files)!=2 or not re.fullmatch(r'[0-9a-f]{64}  /tmp/f\.prg',files[0])
                or files[1]!=digest(source)+'  /tmp/a.gpx'):
            raise ValueError('容器内程序或回放输入不符')
        zero, actions, times = read_schedule(base.with_suffix('.ui'),'field',plan=PLAN,seconds=STOP)
        starts.append(zero)
        path = base.with_suffix('.fit')
        fit = recording(path,route,include_gaps=True)
        summary = inspect(path)
        observed = observations(actions)
        ops, clocks = compare_clocks(observed,summary)
        laps = compare_laps(observed,summary,ops)
        checked = fit['crosscheck']
        matches = fit.pop('matches')
        if (not matches or any(len(ids)!=1 for _,ids in matches)
                or any(a[1][0]>b[1][0] for a,b in zip(matches,matches[1:]))):
            issues.append(f'{tag} 轨迹对应异常')
        if not summary['lap_check']['distance_m_ok']:
            issues.append(f'{tag} 分圈里程合计异常')
        if checked['issues'] or checked['pauses']!=8 or checked['laps']!=10 or laps['reason']:
            issues.append(f"{tag} 分圈或事件异常，{laps['reason'] or checked['issues']}")
        frames = screen(folder,tag,times)
        n = 8 if tag=='laps-map' else 0
        if len(frames['paused'])!=n or any(
                not (actions[f'lap{i}']<w['entry_ms'][0]<w['exit_ms'][1]<actions[f'lap{i+1}'])
                for i,w in enumerate(frames['paused'],1)):
            issues.append(f'{tag} 暂停画面与分圈不符')
        elif tag=='laps-map' and laps['laps']:
            for i,w in enumerate(frames['paused'],1):
                millis = summary['duration_sources']['lap_pauses_ms'][i]
                if not w['min_ms']<=millis<=w['max_ms']:
                    issues.append(f'地图第 {i+1} 圈暂停时长超出画面采样范围')
        distance = summary['finish']['lap_to_session_m']
        if distance is None:
            issues.append(f'{field}组缺少活动摘要或末圈终点')
        elif distance>30:
            issues.append(f'{field}组摘要与末圈终点相距 {distance:.2f} 米')
        if fit['over_5s']:
            issues.append(f"{field}组有 {fit['over_5s']} 处定位间隔超过 5 秒")
        for k in clocks['outside_tolerance']:
            issues.append(f"{field}组{labels[k]}相差 {clocks['summary_minus_observed'][k]:+.3f} 秒（超差）")
        runs[tag] = dict(program=files[0][:64],actions_ms=actions,operations=ops,clocks=clocks,
                         lap_clock=laps,duration_sources=summary['duration_sources'],
                         fit=fit,screen=frames,lap_check=summary['lap_check'],
                         finish=summary['finish'],timeline=summary['timeline'])
    a,b = runs.values()
    skew = abs(starts[0]-starts[1])
    if (skew>250 or a['program']==b['program'] or
            a['fit']['crosscheck']['sha256']==b['fit']['crosscheck']['sha256']):
        raise ValueError('起播不同步或两组程序、活动文件重复')
    return dict(gpx=digest(source),skew_ms=skew,runs=runs,issues=issues)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--source', type=Path, default=Path('build/hk/route.gpx'))
    parser.add_argument('--generate', action='store_true')
    parser.add_argument('--html',type=Path,help='另存离线逐圈复核页')
    args = parser.parse_args()
    if args.html and args.html.suffix.lower()!='.html':
        parser.error('复核页请使用 .html 扩展名')
    data = trajectory(args.source, POINTS)
    if args.generate:
        (args.folder/'laps.gpx').write_bytes(data)
    else:
        result = review(args.folder, data)
        if args.html:
            from tools.lap_clock_report import render
            args.html.write_text(render(result),encoding="utf-8")
        print(json.dumps(result, indent=2, ensure_ascii=False))
        if result['issues']:
            parser.exit(1,'存在待复核项，详见报告。\n')
