"""核对香港路线起点向西离图、向东返回时的方向提示、计时和 FIT。"""
import argparse
import json
import math
from pathlib import Path

import numpy as np

from bundle import digest
from maps import tracks
from tools.edge_trial import EDGE_SHA,SAMPLE,profile_stats
from tools.nav_trials import nearest
from tools.replay_gaps import playback,report


def distances(source,track):
    if digest(source)!=SAMPLE or digest(track)!=EDGE_SHA:
        raise ValueError('需使用香港固定路线和离图回放')
    route=np.array(next(tracks(source)))
    center=(route.min(axis=0)+route.max(axis=0))/2
    scale=[111320*np.cos(np.radians(center[1])),-111320]
    points=np.asarray(playback(track))[:,::-1]
    return nearest((points-center)*scale,(route-center)*scale)


def check_prompt(prompt,dx,dy,reference):
    # 此回放只有向西离开起点时触发偏航，最近路线应在东侧。
    if reference>=251 or reference<=25:
        if (prompt,dx,dy)!=('OFF ROUTE','-','-'):
            raise ValueError('超出范围或已接近路线时应隐藏方向')
        return None
    x,y=int(dx)/10,int(dy)/10
    meters=math.hypot(x,y)
    error=abs(meters-reference)
    if error>1 or x<meters*.99:
        raise ValueError('返回向量与原始路线不符')
    # 日志向量取整到分米，显示距离由未取整的浮点数向下取整。
    if not any(prompt==f'OFF {math.floor(meters+delta)}m E' for delta in (-.08,.08)):
        raise ValueError('显示的距离或方位与向量不符')
    return round(error,3)


def review_prompts(text,reference):
    frames={}
    prompts={}
    for line in text.splitlines():
        if line.startswith('NAV25,'):
            _,seq,_,count,_,_,off=line.split(',')
            if int(seq)!=len(frames)+1 or off not in ('0','1'):
                raise ValueError('导航回调编号或状态异常')
            frames[int(seq)]=(int(count),off=='1')
        elif line.startswith('RET31,'):
            _,seq,prompt,x,y=line.split(',')
            if int(seq)!=len(frames) or int(seq) in prompts:
                raise ValueError('返回方向缺少对应定位或有重复')
            prompts[int(seq)]=(prompt,x,y)
    if len(frames)>len(reference) or len(frames)<100:
        raise ValueError('本次回放的有效定位数量不符')
    if set(prompts)!={n for n,(_,off) in frames.items() if off}:
        raise ValueError('偏航与提示未一一对应')
    samples=[]
    previous=-1
    for n,values in prompts.items():
        if values[0]=='OFF ROUTE':
            check_prompt(*values,reference[n-1])
            continue
        # 模拟器可能重复上一秒的定位，或跳过一点。按一秒容差找唯一
        # 的距离候选，保留重复点和偏移，不能据此断言回调与输入一一对应。
        candidates=[]
        for index in range(max(0,n-2),min(n+1,len(reference))):
            try:
                error=check_prompt(*values,reference[index])
            except ValueError:
                continue
            candidates.append((index,error))
        if len(candidates)!=1 or candidates[0][0]<previous:
            raise ValueError(f'第 {n} 条返回提示无法唯一匹配或点序倒退')
        previous,error=candidates[0]
        samples.append(dict(seq=n,source_index=previous,segments=frames[n][0],
                            label=values[0],error_m=error))
    if not any(row['seq']<45 for row in samples) or not any(row['seq']>46 for row in samples):
        raise ValueError('去程或回程缺少返回方向')
    return dict(off_frames=len(prompts),direction_frames=len(samples),
                shifted=sum(v['seq']-1!=v['source_index'] for v in samples),
                max_error_m=max(v['error_m'] for v in samples),samples=samples)


def review(folder,source,expected):
    from tools.activity_fit import inspect
    from tools.fit_crosscheck import check
    track=folder/'edge.gpx'
    reference=distances(source,track)
    log=folder/'profile.csv'
    text=log.read_text()
    stats=profile_stats(text,expected)
    if not stats['within_memory'] or stats['callback']['p95_ms']>2000:
        raise ValueError('性能采样超过目标')
    prompts=review_prompts(text,reference)
    path=folder/'return-probe.fit'
    decoded=check(path)
    fit=inspect(path)
    trace=report(path,playback(track))
    actions=decoded['actions']
    if (len(actions['manual'])!=1 or abs(actions['manual'][0]-60.25)>2
            or actions['distance'] or actions['pause'] or abs(fit['timer_s']-122.5)>2
            or trace['matched']<.95*trace['timer_gps']):
        raise ValueError('FIT 的计时、手动圈或回放位置与试验不符')
    return dict(input_sha256=EDGE_SHA,route_sha256=SAMPLE,log_sha256=digest(log),
                profile=stats,returns=prompts,decoded=decoded,lap_check=fit['lap_check'],
                timer_s=fit['timer_s'],positions=fit['timer_gps'],matched=trace['matched'],gaps=trace['gaps'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--expected',type=int,required=True)
    args=parser.parse_args()
    print(json.dumps(review(args.folder,Path('build/hk/route.gpx'),args.expected),
                     ensure_ascii=False,indent=2))
