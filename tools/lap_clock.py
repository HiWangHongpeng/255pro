"""对照每圈 FIT 计时与独立操作时间。可单独复制到离线模拟器，不依赖第三方库。"""

# 第一圈和末圈没有暂停。其余八圈按对称顺序安排四种暂停时刻。
OFFSETS = (None, (0,0), (.5,.5), (0,.5), (.5,0), (.5,0), (0,.5), (.5,.5), (0,0), None)
LAP_S = 14
STOP = len(OFFSETS)*LAP_S


def commands():
    for n, offsets in enumerate(OFFSETS):
        base = n*LAP_S
        if n:
            yield base, 'lap'+str(n)
        if offsets:
            yield base+3+offsets[0], 'pause'+str(n)
            yield base+9+offsets[1], 'resume'+str(n)


def split_laps(actions):
    """按手动圈、距离圈和最终停止切分操作表。无法判定圈界时返回 None。"""
    laps = []
    start = 0
    paused = None
    intervals = []
    previous = 0
    for action in actions:
        kind = action['kind']
        when = float(action['at_s'])
        if when <= previous or (laps and laps[-1]['kind']=='stop'):
            return None
        previous = when
        if kind == 'pause' and paused is None:
            paused = when
        elif kind == 'resume' and paused is not None:
            intervals.append((paused,when))
            paused = None
        elif kind in ('manual','distance','stop') and paused is None:
            laps.append(dict(kind=kind,start_s=start,end_s=when,pauses=intervals))
            start, intervals = when, []
        else:
            return None
    if not laps or laps[-1]['kind']!='stop' or laps[-1]['end_s']!=previous:
        return None
    return laps


def compare_laps(observed, fit, operations):
    """以原圈消息的毫秒级暂停总量为准，不把一圈内的总量分摊到多次暂停。"""
    def unresolved(reason):
        return dict(reason=reason,laps=[])

    if any(operations.get(k) for k in ('missing','extra','order_conflicts')):
        return unresolved('操作未逐一配对或顺序冲突')
    timeline = fit['timeline']
    sources = fit['duration_sources']
    pauses = sources.get('lap_pauses_ms', [])
    checks = fit.get('lap_check',{})
    if (not pauses or sources['issues'] or timeline['issues'] or
            not all(checks.get(k) for k in ('ordered','count_ok','timer_s_ok'))):
        return unresolved('分圈或时长来源未通过核对')
    host = split_laps(observed)
    events = split_laps(timeline['actions'])
    if host is None or events is None:
        return unresolved('同秒操作或暂停边界无法区分')
    if len(host) != len(events) or len(events) != len(pauses):
        return unresolved('分圈数量与触发次数不一致')

    def total(lap):
        return sum(b-a for a,b in lap['pauses'])

    rows = []
    accumulated = 0
    for i,(h,e,value) in enumerate(zip(host,events,pauses,strict=True),1):
        if h['kind'] != e['kind'] or len(h['pauses']) != len(e['pauses']):
            return unresolved('分圈触发类型或圈内暂停次数不一致')
        actual = total(h)
        debit = value/1000
        # 正值表示 FIT 计入的暂停比观察短。净计时还受经过时间偏差影响。
        difference = actual - debit
        accumulated += difference
        rows.append(dict(lap=i, trigger=h['kind'], count=len(h['pauses']),
                         observed_s=round(actual,3), events_s=round(total(e),3),
                         lap_s=debit, shortfall_s=round(difference,3),
                         cumulative_s=round(accumulated,3)))
    return dict(reason=None,laps=rows,shortfall_s=round(accumulated,3))
