"""对照不同停止时刻的 FIT。只用同一 GPX 的唯一点序核查停止前的缺测。"""
import argparse
import json
from pathlib import Path
import re
import zlib

from PIL import Image

from bundle import digest
from tools.branch_trial import SCHEDULE, analyze_run, generate
from tools.finish_trial import finish_points
from tools.replay_gaps import playback
from tools.resume_report import render

EXTENDED = '53e6ef270f5cc318af232244cb44efe14d46cd26d82839760c680ab204583a81'
FIELDS = {'map': '地图', 'control': '纯计时'}


def schedule(folder):
    early = (folder/'early.txt').read_text().strip()
    if early not in ('55', '59'):
        raise ValueError('只支持第 55 或 59 秒停止的对照')
    return {'early':int(early), 'late':75}


def after_resume(group):
    """两段计时、操作对齐且最后一段所有定位的点序唯一、递增。"""
    segments = group['timer_segments']
    if len(segments) != 2 or any(group['operations'].get(k)
                                for k in ('missing', 'extra', 'order_conflicts')):
        return []
    last = segments[-1]
    fixes = [(s, i) for s, i in group['fixes'] if last['start_s'] <= s <= last['end_s']]
    if (any(i is None for s, i in fixes)
            or any(x >= y or i >= j for (x,i),(y,j) in zip(fixes,fixes[1:]))):
        return []
    return fixes


def compare_tail(early, late):
    """以早停组末条定位及末圈终点为界。在延长组只认恢复后的连续计时段。"""
    a, b = early['indices']['record'], early['indices']['lap']
    result = dict(record=a, lap=b, status='unresolved')
    short = after_resume(early)
    if a is None or b is None or b < a or not short or short[-1][1] != a:
        return result
    if a == b:
        return dict(result, status='same_endpoint')
    fixes = after_resume(late)
    ids = [i for s, i in fixes]
    if a not in ids or ids[-1] <= b:
        return result
    first = ids.index(a)
    end = next(k for k, point in enumerate(ids) if point > b)
    span = fixes[first:end+1]
    intervals = [t-s for (s,_),(t,_) in zip(span, span[1:])]
    return dict(result, status='sampled' if end > first+1 else 'skipped',
                through_lap=ids[first+1:end], next_after_lap=ids[end],
                intervals_s=intervals, max_gap_s=max(intervals))


def reference_span(group):
    """上轮末条定位为第 48 点。复查其后的 10 秒，缺端点时不推断经过时间。"""
    fixes = after_resume(group)
    times = {i:s for s, i in fixes}
    if 48 not in times or 58 not in times:
        return None
    return dict(start_s=times[48], end_s=times[58], elapsed_s=times[58]-times[48],
                interior=[i for i in times if 48 < i < 58])


def inputs(folder, name):
    rows = (folder/f'{name}.sha256').read_text().splitlines()
    if (len(rows) != 2 or not re.fullmatch(r'[a-f0-9]{64}  /tmp/f\.prg', rows[0])
            or rows[1] != EXTENDED+'  /tmp/a.gpx'):
        raise ValueError(f'{name} 模拟器输入校验日志不符')
    return rows[0][:64]


def review(folder):
    path = folder/'extended.gpx'
    if digest(path) != EXTENDED:
        raise ValueError('请使用固定的 85 点漂移回放')
    track = playback(path)
    trials, programs = {}, {}
    stops = schedule(folder)
    seen = set()
    for phase, stop in stops.items():
        for field in FIELDS:
            name = phase+'-'+field
            program = inputs(folder, name)
            if programs.setdefault(field, program) != program or len(set(programs.values())) != len(programs):
                raise ValueError('同类字段须使用同一程序，地图和纯计时程序必须不同')
            fit = folder/f'{name}.fit'
            key = digest(fit)
            if key in seen:
                raise ValueError('每组都要单独保存 FIT')
            seen.add(key)
            row = analyze_run(fit, track, (*SCHEDULE[:-1], ('stop',stop)))
            row['indices'] = finish_points(fit, track)
            row['over_5s'] = len(row['gaps'])
            trials[name] = row
    pairs = {field:compare_tail(trials['early-'+field], trials['late-'+field]) for field in FIELDS}
    return dict(input_sha256=EXTENDED, programs=programs, stops=stops, pairs=pairs,
                span_48_58={k:reference_span(r) for k,r in trials.items()}, trials=trials)


def capture_summary(folder, name, stop, *, times=None):
    """逐帧保留读数，同一像素图只需人工读一次。新图案不自动填值。"""
    raw = zlib.decompress((folder/name/'memory.z').read_bytes())
    if times is None:
        times = json.loads((folder/name/'stamps.json').read_text())
    if (len(raw) != stop*4*190*26*4 or len(times) != stop*4 or
            any(type(t) is not int for t in times) or any(t < s for s,t in zip(times,times[1:]))):
        raise ValueError('状态栏图像数量或采样时间不符')
    image = Image.frombytes('RGB',(190,26*len(times)),raw,'raw','BGRX')
    strips = [image.crop((0,26*i,190,26*(i+1))) for i in range(len(times))]
    return times, strips


def contact_sheet(folder, out):
    out.mkdir(parents=True, exist_ok=True)
    tiles, codes, sample_times = [], {}, {}
    for phase, stop in schedule(folder).items():
        for field in FIELDS:
            name = phase+'-'+field
            times, strips = capture_summary(folder, name, stop)
            series = []
            for t, strip in zip(times, strips):
                code = codes.setdefault(strip.tobytes(), len(codes))
                if code == len(tiles):
                    tiles.append(strip)
                series.append([t, code])
            sample_times[name] = series
            for frame in (folder/name).glob('*.z'):
                if frame.stem.isdigit():
                    raw = zlib.decompress(frame.read_bytes())
                    Image.frombytes('RGB',(1100,630),raw,'raw','BGRX').save(out/f'{name}-{frame.stem}.png')
    sheet = Image.new('RGB',(190,26*len(tiles)))
    for i, tile in enumerate(tiles):
        sheet.paste(tile,(0,26*i))
    sheet.save(out/'status.png')
    (out/'samples.json').write_text(json.dumps(sample_times)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--generate',type=Path,metavar='GPX',help='从固定的香港路线生成回放输入')
    parser.add_argument('--screens',type=Path,help='另存原始画面、状态栏读数和逐帧时间表')
    parser.add_argument('--html',type=Path,help='另存计时段对照页')
    args = parser.parse_args()
    if args.generate:
        if generate(args.generate,args.folder/'extended.gpx',extended=True) != EXTENDED:
            parser.error('生成的回放与存档不符')
        print(EXTENDED)
    else:
        data = review(args.folder)
        if args.screens:
            contact_sheet(args.folder,args.screens)
        if args.html:
            if args.html.suffix.lower() != '.html':
                parser.error('请使用 .html 扩展名')
            rows = [(f'{stop} 秒 · {label}',data['trials'][phase+'-'+field])
                    for phase,stop in data['stops'].items() for field,label in FIELDS.items()]
            args.html.write_text(render(rows,'断网模拟器 · 香港路线合成漂移 · 真机待验'),encoding='utf-8')
        print(json.dumps(data,indent=2,ensure_ascii=False))
        if (any(r['issues'] or r['gaps'] for r in data['trials'].values())
                or any(p['status']=='unresolved' for p in data['pairs'].values())):
            parser.exit(1,'存在未配对或记录告警，请查看对照报告。\n')
