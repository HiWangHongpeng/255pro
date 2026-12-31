"""对照含内存读数与原版地图字段，检查两次暂停、恢复及原厂 FIT。"""
from functools import lru_cache
import argparse
import json
from pathlib import Path

from tools.ahead_trial import trajectory

SECONDS = 144
POINTS = 152


PLAN = dict(start=-400, play=0, lap=13000, pause=26000, resume=35000,
            pause2=115000, resume2=125000, stop=144000, save=144400)
TAGS = ('meter-map', 'meter-control')
CHECKS = (21, 31, 42, 110, 120, 134)
WINDOWS = {'first':range(29,35), 'second':range(118,125),
           'running':[*range(4,26), *range(38,115), *range(128,144)]}


def expected_events(actions):
    names = ('lap', 'pause', 'resume', 'pause2', 'resume2', 'stop')
    return [dict(kind='manual' if key=='lap' else key.rstrip('2'),
                 at_s=(actions[key]-actions['start'])/1000) for key in names]


@lru_cache(maxsize=1)
def template():
    import numpy as np
    from PIL import Image
    from bundle import digest

    path = Path('docs/measurements/ram/calibration.png')
    if digest(path)!='14aaf6dcd53fb52661a334dfd11cda6d36829380e75181a2cf8f598c51d8e18f':
        raise ValueError('暂停页参考图发生变化，请重新核对')
    with Image.open(path) as im:
        return np.all(np.asarray(im)[152:163,84:112] == 255,axis=2)


def ram_label(image):
    """只在固定 SDK 的 260 像素画面上匹配白色 RAM 字样，数字另行人工判读。"""
    import numpy as np
    if image.size != (260,260) or image.mode != 'RGB':
        raise ValueError('需要原始 260×260 RGB 截图')
    whites = np.all(np.asarray(image)[152:163,70:142] == 255,axis=2)
    candidates = np.lib.stride_tricks.sliding_window_view(whites,(11,28))
    return bool(np.any(np.all(candidates == template(),axis=(-1,-2))))


def frames(folder, tag, times, screens):
    from tools.ahead_trial import screenshot, pixels

    result = {}
    for window, seconds in WINDOWS.items():
        red, arrows, labels = 0, 0, 0
        for i in seconds:
            image = screenshot(folder, tag, i)
            labels += int(ram_label(image))
            red += int(image.getpixel((130,130)) == (255,0,0))
            arrows += int(len(pixels(image))>0)
            if screens and i in CHECKS:
                image.save(screens/f'{tag}-{i}.png')
        result[window] = dict(frames=len(seconds), center_red=red, arrow=arrows, ram_label=labels)
    return dict(windows=result, screenshots_ms={str(i):times[4*i] for i in CHECKS})


def screen_issues(runs, memory):
    issues = []
    for tag in TAGS:
        windows = runs[tag]['windows']
        for phase, seconds in WINDOWS.items():
            result = windows[phase]
            count = len(seconds)
            if result['frames']!=count or result['center_red']!=count:
                issues.append(f'{tag} {phase} 的中心定位点不完整')
            expected = count if tag=='meter-map' and phase!='running' else 0
            if result['ram_label'] != expected:
                issues.append(f'{tag} {phase} 的白色 RAM 字样与预期不符，需核对画面和版本')
            if phase!='running' and result['arrow']:
                issues.append(f'{tag} {phase} 暂停期间中央仍有黄色像素，需核对方向箭头')
        if memory[tag]['unknown']:
            issues.append(f'{tag} 有未核对的状态栏读数')
    return issues


def clock_issues(runs):
    # 事件逐一配对仍可能有累计偏差。保留原 2 秒阈值和失败退出码，先输出完整证据。
    labels = dict(timer_s='净计时', paused_s='累计暂停', elapsed_s='经过时间')
    issues = []
    for tag, name in zip(TAGS, ('新版','旧版'),strict=True):
        clocks = runs[tag]['clocks']
        for k in clocks['outside_tolerance']:
            diff = clocks['summary_minus_observed'][k]
            issues.append(f'{name}活动摘要的{labels[k]}与操作表相差 {diff:+.3f} 秒，超出 2 秒容差。')
    return issues


def review(folder, data, screens=None):
    import re
    from bundle import digest
    from tools.ahead_trial import read_schedule
    from tools.activity_fit import inspect
    from tools.field_memory import measure
    from tools.outdoor import compare_clocks
    from tools.replay_gaps import playback
    from tools.stationary import recording

    source = folder/'meter.gpx'
    if source.read_bytes() != data:
        raise ValueError('回放路线与计划不符')
    route = playback(source)
    if screens:
        screens.mkdir(parents=True,exist_ok=True)
    runs, starts = {}, []
    for tag in TAGS:
        base = folder/tag
        files = base.with_suffix('.sha256').read_text().splitlines()
        if (len(files) != 2 or not re.fullmatch(r'[0-9a-f]{64}  /tmp/f\.prg',files[0])
                or files[1] != digest(source)+'  /tmp/a.gpx'):
            raise ValueError('容器内程序或回放输入不符')
        zero, actions, times = read_schedule(base.with_suffix('.ui'), 'field', plan=PLAN,seconds=SECONDS)
        starts.append(zero)
        path = base.with_suffix('.fit')
        fit = recording(path, route, include_gaps=True)
        summary = inspect(path)
        operations, clocks = compare_clocks(expected_events(actions),summary)
        matches = fit.pop('matches')
        if not matches or any(len(ids)!=1 for _,ids in matches):
            raise ValueError('存在无法唯一对应输入轨迹的记录')
        fixes = [[s,ids[0]] for s,ids in matches]
        if any(a[1]>b[1] for a,b in zip(fixes,fixes[1:])):
            raise ValueError('输入点序倒退')
        checked = fit['crosscheck']
        if (operations['missing'] or operations['extra'] or operations.get('order_conflicts')
                or checked['issues'] or checked['pauses'] != 2
                or checked['laps'] != 2):
            raise ValueError(f'{tag} 分圈或两次暂停恢复未完整配对')
        runs[tag] = dict(program=files[0][:64],actions_ms=actions,
                         sample_gap_ms=max(b-a for a,b in zip(times,times[1:])),
                         operations=operations,clocks=clocks,fixes=fixes,fit=fit,
                         lap_check=summary['lap_check'],lap_positions=summary['lap_positions'],
                         **frames(folder,tag,times,screens))
    new,old = runs.values()
    skew = abs(starts[0]-starts[1])
    if (skew > 250 or new['program']==old['program'] or
            new['fit']['crosscheck']['sha256']==old['fit']['crosscheck']['sha256']):
        raise ValueError('两组起播不同步，或程序、活动文件重复')
    memory = measure(folder,TAGS,SECONDS,screens)
    return dict(gpx=digest(source), skew_ms=skew, runs=runs, memory=memory,
                issues=screen_issues(runs,memory)+clock_issues(runs))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--source', type=Path, default=Path('build/hk/route.gpx'))
    parser.add_argument('--generate', action='store_true')
    parser.add_argument('--screens', type=Path)
    args = parser.parse_args()
    data = trajectory(args.source, POINTS)
    if args.generate:
        (args.folder/'meter.gpx').write_bytes(data)
    else:
        result = review(args.folder, data, args.screens)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        if result['issues']:
            parser.exit(1,'存在计时、画面或内存待核对项，详见报告。\n')
