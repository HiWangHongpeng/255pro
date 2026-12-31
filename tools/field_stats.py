"""汇总普通预算诊断字段输出。P95 用最近秩计算，缺少或跳过的定位单独拒绝。"""
import argparse
import json
import math
from pathlib import Path


def quality_stats(text,frames):
    """核对诊断字段收到的位置质量和绘制时间。旧版没有 FIX19 行。"""
    counts = {}
    accepted = []
    missing = []
    last = None
    for line in text.splitlines():
        if not line.startswith('FIX19,'):
            continue
        _,tick,quality,has_position,used = line.split(',')
        tick = int(tick)
        if (quality not in ('null','0','1','2','3','4') or has_position not in ('0','1')
                or used not in ('0','1') or (last is not None and tick<last)):
            raise ValueError('定位诊断值无效或时间倒序')
        last = tick
        if (used=='1') != (has_position=='1' and quality not in ('0','1')):
            raise ValueError('定位质量与接收状态不符')
        counts[quality] = counts.get(quality,0)+1
        if used=='1':
            accepted.append(tick)
        elif accepted and (not missing or missing[-1]!=len(accepted)):
            missing.append(len(accepted))
    if not counts:
        return {}
    if accepted!=[row[0]-row[2] for row in frames]:
        raise ValueError('有效定位与绘制时间无法一一对应')
    return dict(quality_counts=counts,losses=len(missing),
                recovery_draw_ms=[frames[n][2] for n in missing if n<len(frames)])


def summarize(text,expected):
    if any(mark in text.lower() for mark in ('app crash','error:', 'watchdog')):
        raise ValueError('日志中存在崩溃或异常')
    rows = []
    for line in text.splitlines():
        if not line.startswith('FR08,'):
            continue
        row = list(map(int,line.split(',')[1:]))
        if len(row)!=13:
            raise ValueError('诊断记录不完整')
        rows.append(row)
    frames = [r for r in rows if r[2]>=0]
    if (expected<1 or len(frames)!=expected or rows[-1][1]!=expected
            or [r[1] for r in frames]!=list(range(1,expected+1))):
        raise ValueError(f'定位回调与绘制不匹配，实际 {len(frames)} 帧，预期 {expected}')
    if any(r[11] or not 0<r[10]<=262144 or r[9]<=0 or r[6]>36 or
           r[8]<=0 or r[8]+r[9]!=r[10] or r[4]<0 or r[3]<0 or
           (r[2]>=0 and (r[12]!=1 or r[2]<r[4])) for r in rows):
        raise ValueError('存在未绘制定位、测试内存池或缓存越界')
    def metrics(values):
        values = sorted(values)
        return {'p95_ms':values[math.ceil(len(values)*.95)-1],'max_ms':values[-1]}
    swaps = [r[2] for r in frames if r[5]>0]
    gaps = [b[0]-a[0] for a,b in zip(rows,rows[1:])]
    if any(g<0 for g in gaps):
        raise ValueError('时钟回退或多次启动混在一起，请分段统计')
    recoveries = sum(a[12]==0 and a[1]>0 and b[12]==1 for a,b in zip(rows,rows[1:]))
    arrivals = [r[0]-r[2] for r in frames]
    intervals = [b-a for a,b in zip(arrivals,arrivals[1:])]
    if any(g<0 for g in intervals):
        raise ValueError('定位回调时间倒序')
    peak = max(max(r[7],r[8]) for r in rows)
    return dict(max_update_gap_ms=max(gaps,default=0),recoveries=recoveries,
                max_fix_gap_ms=max(intervals,default=0),fix_gaps_over_5s=sum(g>5000 for g in intervals),
                enough_samples=len(frames)>=100,fixes=len(frames),updates=len(rows),switches=len(swaps),
                tiles_max=max(r[6] for r in rows),used_max_bytes=peak,
                min_free_bytes=min(r[9] for r in rows),budget_bytes=max(r[10] for r in rows),
                within_memory=peak<=205*1024,callback=metrics(r[2] for r in frames),
                compute=metrics(r[3] for r in frames),render=metrics(r[4] for r in frames),
                swap=metrics(swaps) if swaps else None,
                lost_after=any(r[1]==expected and r[12]==0 for r in rows),
                **quality_stats(text,frames))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log',type=Path)
    parser.add_argument('--expected',type=int,default=96)
    args = parser.parse_args()
    try:
        result = summarize(args.log.read_text(),args.expected)
    except ValueError as exc:
        parser.exit(1,f'采样检查失败，{exc}\n')
    print(json.dumps(result,indent=2))
    if not result['within_memory'] or result['callback']['p95_ms']>2000:
        raise SystemExit(1)
