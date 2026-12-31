"""观察员标记地图页切换。按两套计时独立求交，所有区间使用相对毫秒。"""

VIEWS = ('shown','away','unknown')


def split(log):
    """从第二版日志分离页面观察和原厂操作，保留同毫秒的输入顺序。"""
    current = log.get('initial')
    if current not in VIEWS:
        raise ValueError('缺少开始时的地图页状态')
    actions = []
    spans = []
    start = 0
    active = False
    for event in log['events']:
        kind, at = event['kind'],event['ms']
        if kind in VIEWS:
            if not active or kind==current:
                raise ValueError('地图页状态重复或不在活动内')
            spans.append(dict(view=current,start_ms=start,end_ms=at))
            start,current = at,kind
        else:
            actions.append(event)
            if kind=='start':
                if len(actions)!=1:
                    raise ValueError('重复开始活动')
                active = True
            elif kind=='stop':
                if not active:
                    raise ValueError('地图观察重复停止')
                spans.append(dict(view=current,start_ms=start,end_ms=at))
                active = False
            elif kind=='save' and active:
                raise ValueError('地图观察在停止前记录了保存')
    return actions,spans


def count(spans,windows):
    """窗口和观察区间均按时间顺序排列。观察结束后 FIT 仍在计时的部分计为未确认。"""
    totals = dict.fromkeys(VIEWS,0)
    windows_ms = 0
    i = 0
    for start,end in windows:
        windows_ms += end-start
        while i<len(spans):
            span = spans[i]
            if span['start_ms']>=end:
                break
            overlap = min(end,span['end_ms'])-max(start,span['start_ms'])
            totals[span['view']] += max(0,overlap)
            if span['end_ms']>end:
                break
            i += 1
    outside = windows_ms-sum(totals.values())
    totals['unknown'] += outside
    low = totals['shown']
    high = low+totals['unknown']
    return dict(timer_s=windows_ms/1000,shown_s=low/1000,away_s=totals['away']/1000,
                unknown_s=totals['unknown']/1000,after_stop_s=outside/1000,
                min_fraction=low/windows_ms if windows_ms else None,
                max_fraction=high/windows_ms if windows_ms else None,
                threshold=('unconfirmed' if not windows_ms else
                           'below' if high*5<windows_ms*4 else
                           'at_least' if low*5>=windows_ms*4 else 'unconfirmed'))


def compare(observer,rows,fit,row=None):
    """调用前须验证日志与操作表一致。独立观察与 FIT 都以第一次开始计时为零点。"""
    spans = observer.get('map_spans')
    if not spans:
        return None
    start = 0
    windows = []
    for event in rows:
        ms = round(float(event['at_s'])*1000)
        if event['kind']=='resume':
            start = ms
        elif event['kind'] in ('pause','stop'):
            windows.append((start,ms))
    observed = count(spans,windows)
    recorded = count(spans,[(round(s['start_s']*1000),round(s['end_s']*1000))
                            for s in fit['timer_segments']])
    issues = []
    result = dict(observer=observed,fit=recorded,issues=issues)
    if recorded['after_stop_s']:
        issues.append('FIT 计时超出地图观察结束时刻，超出部分计入未确认')
    if observed['threshold']!=recorded['threshold']:
        issues.append('按操作表和 FIT 计时得出的地图可见比例分属不同的 80% 区间')
    if row:
        seconds = float(row['map_s'])
        result['declared_s'] = seconds
        if row['mode']=='stock' and any(s['view']=='shown' for s in spans):
            issues.append('原厂无字段基线出现地图可见标记，请核对观察对象')
        if any(abs(seconds-sample['shown_s'])>1 for sample in (observed,recorded)):
            issues.append('耗电表 map_s 与已确认的地图可见时长相差超过 1 秒')
        if row['mode']=='long' and any(s['threshold']!='at_least' for s in (observed,recorded)):
            issues.append('地图页观察不足以确认长测计时内可见至少 80%')
    return result
