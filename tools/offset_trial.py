"""香港合成轨迹复核。依据诊断字段实际收到的位置独立检查返回方向。"""
import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from bundle import digest
from maps import tracks
from tools.edge_trial import EDGE_SHA, SAMPLE, generate, profile_stats
from tools.nav_trials import nearest
from tools.replay_gaps import playback, report
from tools.return_trial import check_prompt, compare_branches, diagnose_prompts, fit_match


BEND_SHA = '42cbc22cfeeafbbeea62137b5d3b2e8fc340c14054f722d7e72af35cd2c2d08a'


def bend(track, output):
    """回程最初 7 个点北移，令折返处时间窗内的位置可区分。"""
    if digest(track) != EDGE_SHA:
        raise ValueError('需使用固定离图回放')
    ET.register_namespace("", "http://www.topografix.com/GPX/1/1")
    tree = ET.parse(track)
    points = tree.findall('.//{*}trkseg/{*}trkpt')
    for i, meters in enumerate((4, 4, 4, 4, 3, 2, 1), 46):
        p = points[i]
        p.set('lat', f"{float(p.get('lat')) + meters / 111320:.10f}")
    tree.write(output, encoding='utf-8', xml_declaration=True)
    return digest(output)


def ordered_candidates(rows):
    """保留能出现在至少一种完整非递减匹配中的点。允许重复定位，不强制补点。"""
    forward = []
    low = 0
    for row in rows:
        kept = [i for i in row if i >= low]
        if not kept:
            return None
        forward.append(kept)
        low = min(kept)
    high = float('inf')
    for row in reversed(forward):
        row[:] = [i for i in row if i <= high]
        high = max(row)
    return forward


def correspondence(rows):
    ordered = ordered_candidates(rows)
    result = dict(total=len(rows), unique=sum(len(row) == 1 for row in rows),
                  no_match=[n for n, row in enumerate(rows, 1) if not row],
                  possible_order=ordered is not None,
                  ambiguous=[dict(seq=n, candidates=row, ordered=ordered[n-1] if ordered else None)
                             for n, row in enumerate(rows, 1) if len(row) > 1])
    if ordered is not None:
        result['ordered_unique'] = sum(len(row) == 1 for row in ordered)
    return result


def read_frames(text):
    frames = []
    for line in text.splitlines():
        tag, *parts = line.split(',')
        if tag == 'NAV25':
            seq, _, _, _, _, off = map(int, parts)
            if seq != len(frames)+1 or off not in (0, 1):
                raise ValueError('导航序号或偏航状态异常')
            frames.append(dict(seq=seq, off=bool(off)))
        elif tag in ('XY33', 'RET31'):
            if not frames or int(parts[0]) != len(frames) or tag in frames[-1]:
                raise ValueError('位置或提示的序号不符或重复')
            frames[-1][tag] = parts[1:]
    if not frames or any('XY33' not in f or len(f['XY33']) != 2 or
                         ('RET31' in f) != f['off'] for f in frames):
        raise ValueError('缺少位置或偏航提示不匹配')
    return frames


def prompt_errors(frames, distances):
    if len(frames) != len(distances):
        raise ValueError('回调与参考距离数目不一致')
    checks = []
    for f, d in zip(frames, distances):
        if not f['off']:
            continue
        label, dx, dy = f['RET31']
        error = check_prompt(label, dx, dy, d)
        checks.append(dict(seq=f['seq'], label=label, reference_m=round(float(d), 3),
                           error_m=error))
    visible = [r for r in checks if r['error_m'] is not None]
    if not visible or len(visible) == len(checks):
        raise ValueError('未同时覆盖方向显示与隐藏')
    return dict(visible=len(visible), hidden=len(checks)-len(visible),
                max_error_m=max(r['error_m'] for r in visible), checks=checks)


def project(source, track):
    route = np.array(next(tracks(source)))
    center = (route.min(axis=0)+route.max(axis=0))/2
    scale = [111320*np.cos(np.radians(center[1])), -111320]
    return (route-center)*scale, (np.array(track)[:, ::-1]-center)*scale


def audit_positions(text, route, planned):
    frames = read_frames(text)
    xy = np.array([list(map(int, f['XY33'])) for f in frames])/10
    # 与提示独立。以回调位置为准，对原始 GPX 每一段求最近距离。
    prompts = prompt_errors(frames, nearest(xy, route))
    ticks = [int(line.split(',')[1]) for line in text.splitlines()
             if line.startswith('FIX19,') and line.endswith(',1')]
    if len(ticks) != len(frames) or any(a > b for a, b in zip(ticks, ticks[1:])):
        raise ValueError('位置与回调时间不一致')
    elapsed = np.array(ticks)-ticks[0]
    delta = np.linalg.norm(xy[:, None, :]-planned[None, :, :], axis=2)
    valid = (delta <= 1) & (np.abs(elapsed[:, None]-np.arange(len(planned))*1000) <= 3000)
    rows = [np.flatnonzero(row).tolist() for row in valid]
    mapping = correspondence(rows)
    indices = {i for row in rows for i in row}
    mapping['absent_indices'] = sorted(set(range(len(planned)))-indices)
    mapping['consecutive_equal_xy'] = [i+2 for i, (a, b) in enumerate(zip(xy, xy[1:]))
                                       if np.array_equal(a, b)]
    mapping['ordinal_outside_one'] = [dict(seq=i+1, elapsed_ms=int(elapsed[i]), candidates=row)
                                      for i, row in enumerate(rows)
                                      if row and all(abs(j-i) > 1 for j in row)]
    mapping['min_distance_max_m'] = round(float(delta.min(axis=1).max()), 3)
    return mapping, prompts


def fit_order(trace):
    rows = trace['candidate_rows']
    if len(rows) != trace['timer_gps']:
        raise ValueError('FIT 位置数量与匹配行数不符')
    result = correspondence([row['candidates'] for row in rows])
    for row in result['ambiguous']:
        row['elapsed_s'] = rows[row['seq']-1]['elapsed_s']
    return result


def recorded_without_callback(trace, mapping):
    """只报告 FIT 唯一定位且所有有效回调均无候选的 GPX 点。"""
    absent = set(mapping['absent_indices'])
    return [dict(elapsed_s=r['elapsed_s'], source_index=r['candidates'][0])
            for r in trace['candidate_rows']
            if len(r['candidates']) == 1 and r['candidates'][0] in absent]


def history(folder):
    """重算已存档的两份 FIT。在点序约束下保留所有仍有歧义的候选。"""
    results = {}
    for name, part in [('first', '.'), ('repeat', 'repeat')]:
        archive = Path('docs/measurements/rejoin')/part/'results.json'
        original = json.loads(archive.read_text())
        fit = folder/part/'return-probe.fit'
        gpx = folder/part/'edge.gpx'
        if digest(fit) != original['decoded']['sha256'] or digest(gpx) != EDGE_SHA:
            raise ValueError('旧版试验的 FIT 或回放输入与存档不符')
        trace = report(fit, playback(gpx), sequence=True, explain=True)
        if fit_match(trace) != original['fit_match'] or trace['matched'] != original['matched']:
            raise ValueError('旧版 FIT 唯一匹配结果发生变化')
        results[name] = dict(sha256=digest(fit), fit_match=fit_match(trace),
                             fit_order=fit_order(trace))
    return results


def review(folder, source, expected):
    from tools.activity_fit import inspect
    from tools.fit_crosscheck import check

    gpx = folder/'edge.gpx'
    if digest(source) != SAMPLE or digest(gpx) not in (EDGE_SHA, BEND_SHA):
        raise ValueError('需使用香港固定路线及原始或错开折返轨迹')
    log = folder/'profile.csv'
    text = log.read_text()
    stats = profile_stats(text, expected)
    track = playback(gpx)
    route, planned = project(source, track)
    mapping, prompts = audit_positions(text, route, planned)
    reference = nearest(planned, route)
    path = folder/'return-probe.fit'
    decoded = check(path)
    fit = inspect(path)
    trace = report(path, track, explain=True, sequence=True)
    actions = decoded['actions']
    if (decoded['issues'] or decoded['laps'] != 2 or len(actions['manual']) != 1
            or abs(actions['manual'][0]-60.25) > 2 or actions['distance'] or actions['pause']
            or abs(fit['timer_s']-122.5) > 2):
        raise ValueError('FIT 的计时、手动圈或回放时间与试验不符')
    return dict(input_sha256=digest(gpx), route_sha256=SAMPLE, log_sha256=digest(log),
                profile=stats, branches=compare_branches(text, source),
                callbacks=mapping, direct=prompts,
                fit_only=recorded_without_callback(trace, mapping),
                returns=diagnose_prompts(text, reference, False),
                clock_prompts=diagnose_prompts(text, reference, True),
                decoded=decoded, timer_s=fit['timer_s'], gaps=trace['gaps'],
                fit_match=fit_match(trace), fit_order=fit_order(trace))


def failures(result):
    failed = [k for k in ('fit_match', 'returns', 'clock_prompts') if not result[k]['ok']]
    for key in ('callbacks', 'fit_order'):
        if not result[key]['possible_order']:
            failed.append(key)
    profile = result['profile']
    if not (profile['within_memory'] and profile['enough_samples'] and profile['callback']['p95_ms'] <= 2000):
        failed.append('profile')
    return failed


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--expected', type=int, help='核对时指定有效回调数')
    mode.add_argument('--history', action='store_true', help='复核上轮两份 FIT')
    mode.add_argument('--generate', action='store_true', help='生成两条回放轨迹')
    args = parser.parse_args()
    source = Path('build/hk/route.gpx')
    if args.history:
        print(json.dumps(history(args.folder), indent=2))
    elif args.generate:
        same = args.folder/'same'/'edge.gpx'
        bent = args.folder/'bend'/'edge.gpx'
        for p in (same, bent):
            p.parent.mkdir(parents=True, exist_ok=True)
        generate(source, same)
        if bend(same, bent) != BEND_SHA:
            parser.error('错开回放输入与固定样本不一致')
    else:
        result = review(args.folder, source, args.expected)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        failed = failures(result)
        if failed:
            parser.exit(1, '存在未通过项，请核对 '+', '.join(failed)+'。\n')
