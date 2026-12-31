"""仅复核固定香港偏航模拟器样本，按相邻截图估算显示区间。"""
import argparse
import json
from pathlib import Path

from tools.activity_fit import inspect
from tools.ahead_trial import read_schedule,screenshot
from tools.lap_clock_trial import observations
from tools.pulse_trial import PLAN,SECONDS
from tools.visibility import compare
from bundle import digest


def classify(image):
    # 只用于此配色和路线。无红点时仍可能处于地图页。
    counts = {color:n for n,color in image.getcolors(260*260)}
    pixels = [counts.get(color,0) for color in ((0,255,255),(170,85,0),(0,255,0))]
    if min(pixels)>=100:
        return 'shown'
    if not any(pixels):
        return 'away'
    return 'unknown'


def spans(times,states,stop):
    if not (0<=times[0]<times[-1]<=stop) or len(times)!=len(states):
        raise ValueError('截图超出计时区间或状态数量不符')
    result = [dict(view='unknown',start_ms=0,end_ms=times[0])]
    for i,(a,b) in enumerate(zip(times,times[1:])):
        kind = states[i] if b-a<=1500 and states[i]==states[i+1] else 'unknown'
        if result[-1]['view']==kind:
            result[-1]['end_ms'] = b
        else:
            result.append(dict(view=kind,start_ms=a,end_ms=b))
    result.append(dict(view='unknown',start_ms=times[-1],end_ms=stop))
    return result


def review(folder):
    source = json.loads(Path('docs/measurements/pulse/report.json').read_text())['runs']
    result = {}
    for tag in ('pulse-map','pulse-control'):
        record = source[tag]
        path = folder/(tag+'.fit')
        _,actions,times = read_schedule(folder/(tag+'.ui'),'field',plan=PLAN,seconds=SECONDS)
        if digest(path)!=record['decoded']['sha256'] or actions!=record['actions_ms']:
            raise ValueError('请使用偏航试验中对应的原始 FIT 和操作表')
        times = [t-actions['start'] for t in times[::4]]
        states = [classify(screenshot(folder,tag,i)) for i in range(SECONDS)]
        intervals = spans(times,states,actions['stop']-actions['start'])
        fit = inspect(path)
        data = compare(dict(map_spans=intervals),observations(actions),fit)
        result[tag] = dict(sha256=digest(path),frames=SECONDS,map_frames=states.count('shown'),
                           other_frames=states.count('away'),intervals=intervals,
                           estimated=data,max_frame_gap_ms=max(b-a for a,b in zip(times,times[1:])),
                           summary_gap_m=fit['finish']['lap_to_session_m'],gps_gap_s=fit['max_gap_s'])
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    print(json.dumps(review(parser.parse_args().folder),ensure_ascii=False,indent=2))
