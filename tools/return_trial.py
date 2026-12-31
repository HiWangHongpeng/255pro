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
    if (prompt,dx,dy)==('OFF ROUTE','-','-'):
        raise ValueError('参考距离在方向显示范围内，日志中方向已隐藏')
    x,y=int(dx)/10,int(dy)/10
    meters=math.hypot(x,y)
    error=abs(meters-reference)
    if error>1 or x<meters*.99:
        raise ValueError('返回向量与原始路线不符')
    # 日志向量取整到分米，显示距离由未取整的浮点数向下取整。
    if not any(prompt==f'OFF {math.floor(meters+delta)}m E' for delta in (-.08,.08)):
        raise ValueError('显示的距离或方位与向量不符')
    return round(error,3)


def review_prompts(text,reference,*,clock=False):
    frames={}
    prompts={}
    ticks=[]
    for line in text.splitlines():
        if clock and line.startswith('FIX19,') and line.endswith(',1'):
            ticks.append(int(line.split(',')[1]))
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
    if clock and (len(ticks)!=len(frames) or any(a>b for a,b in zip(ticks,ticks[1:]))):
        raise ValueError('缺少有效回调时刻或时钟倒退')
    samples=[]
    previous=-1
    for n,values in prompts.items():
        # 附加复核将实测经过时刻四舍五入至最接近的输入整秒，保留原始毫秒差。
        center=round((ticks[n-1]-ticks[0])/1000) if clock else n-1
        if not 0<=center<len(reference):
            raise ValueError('返回提示时刻超出回放范围')
        if values[0]=='OFF ROUTE':
            try:
                check_prompt(*values,reference[center])
            except ValueError as exc:
                raise ValueError(f'第 {n} 次回调，输入索引 {center}，'
                                 f'参考距离 {reference[center]:.3f} 米，{exc}') from exc
            continue
        # 模拟器可能重复上一秒的定位，或跳过一点。按一秒容差找唯一
        # 的距离候选，保留重复点和偏移，不能据此断言回调与输入一一对应。
        candidates=[]
        for index in range(max(0,center-1),min(center+2,len(reference))):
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
        if clock:
            samples[-1].update(elapsed_ms=ticks[n-1]-ticks[0],center_index=center)
    if not any(row['seq']<45 for row in samples) or not any(row['seq']>46 for row in samples):
        raise ValueError('去程或回程缺少返回方向')
    return dict(off_frames=len(prompts),direction_frames=len(samples),
                shifted=sum(v.get('center_index',v['seq']-1)!=v['source_index'] for v in samples),
                max_error_m=max(v['error_m'] for v in samples),samples=samples)


def diagnose_prompts(text,reference,clock):
    try:
        return dict(ok=True,**review_prompts(text,reference,clock=clock))
    except ValueError as exc:
        return dict(ok=False,issue=str(exc))


def branch_stats(text):
    """比较离图回放的分支匹配状态。进度、解除偏航、恢复读数分别统计。"""
    rows=[]
    for line in text.splitlines():
        if not line.startswith('NAV25,'):
            continue
        seq,_,_,meters,unsure,off=map(int,line.split(',')[1:])
        if seq!=len(rows)+1 or unsure not in (0,1) or off not in (0,1):
            raise ValueError('导航回调编号或状态异常')
        rows.append((seq,meters,unsure,off))
    alarms=[n for n,_,_,off in rows if off]
    if not alarms or alarms!=list(range(alarms[0],alarms[-1]+1)) or alarms[-1]==len(rows):
        raise ValueError('需要一次完整的偏航和解除过程')
    fixed=[n for n,m,u,_ in rows if n>=alarms[0] and not u and m>=0]
    after=[n for n in fixed if n>alarms[-1]]
    return dict(confirmed_off=alarms[0],cleared_off=alarms[-1]+1,
                first_reliable=fixed[0] if fixed else None,
                reliable_after=len(after),total_after=len(rows)-alarms[-1],
                final_m=rows[-1][1],final_uncertain=bool(rows[-1][2]),
                max_progress_m=max(m for _,m,_,_ in rows))


def compare_branches(text,source):
    # edge.gpx 的最后一点就是香港路线的第二个 GPX 点。
    route=next(tracks(source))
    x,y=route[0]
    u,v=route[1]
    length=111320*math.hypot((u-x)*math.cos(math.radians(y)),v-y)
    old=Path('docs/measurements/return/profile.csv')
    baseline=json.loads(old.with_name('results.json').read_text())
    if digest(source)!=SAMPLE or digest(old)!=baseline['log_sha256']:
        raise ValueError('路线或旧版回放与存档不符')
    new=branch_stats(text)
    if (new['first_reliable'] is None or new['final_uncertain']
            or abs(new['final_m']-length)>5 or new['max_progress_m']>length+5):
        raise ValueError('未恢复到首段进度，或曾跳至其他里程分支')
    return dict(expected_m=round(length,2),before=branch_stats(old.read_text()),after=new)


def fit_match(trace):
    minimum=.95
    return dict(minimum=minimum,ok=trace['matched']>=minimum*trace['timer_gps'],
                unresolved=trace.get('unresolved',[]))


def review(folder,source,expected,*,rejoin=False):
    from tools.activity_fit import inspect
    from tools.fit_crosscheck import check
    track=folder/'edge.gpx'
    reference=distances(source,track)
    log=folder/'profile.csv'
    text=log.read_text()
    stats=profile_stats(text,expected)
    if not stats['within_memory'] or stats['callback']['p95_ms']>2000:
        raise ValueError('性能采样超过目标')
    prompts=diagnose_prompts(text,reference,False) if rejoin else review_prompts(text,reference)
    path=folder/'return-probe.fit'
    decoded=check(path)
    fit=inspect(path)
    trace=report(path,playback(track),explain=rejoin)
    quality=fit_match(trace)
    actions=decoded['actions']
    if (len(actions['manual'])!=1 or abs(actions['manual'][0]-60.25)>2
            or actions['distance'] or actions['pause'] or abs(fit['timer_s']-122.5)>2
            or (not rejoin and not quality['ok'])):
        raise ValueError('FIT 的计时、手动圈或回放位置与试验不符')
    result=dict(input_sha256=EDGE_SHA,route_sha256=SAMPLE,log_sha256=digest(log),
                profile=stats,returns=prompts,decoded=decoded,lap_check=fit['lap_check'],
                timer_s=fit['timer_s'],positions=fit['timer_gps'],matched=trace['matched'],gaps=trace['gaps'])
    if rejoin:
        result['branches']=compare_branches(text,source)
        # 保留不达标样本的诊断结果。命令行在输出 JSON 后仍返回非零。
        result['fit_match']=quality
        result['clock_prompts']=diagnose_prompts(text,reference,True)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--expected',type=int,required=True)
    parser.add_argument('--rejoin',action='store_true',help='与旧版离图回放核对重合路段进度')
    args=parser.parse_args()
    result=review(args.folder,Path('build/hk/route.gpx'),args.expected,rejoin=args.rejoin)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if args.rejoin:
        failed=[k for k in ('fit_match','returns','clock_prompts') if not result[k]['ok']]
        if failed:
            parser.exit(1,'有未通过的回放检查，请复核 '+', '.join(failed)+'。\n')
