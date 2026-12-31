"""读入单活动 FIT，核对原厂计时事件并统计计时期间的位置、心率和步频间隙。依赖 fit-tool==0.10.0。"""
import argparse
from collections import Counter, namedtuple
import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path


class TimerSequenceError(ValueError):
    """计时事件无法建立可用于验收的时间窗。"""


def timer_windows(events):
    if any(t is None for t,_ in events):
        raise TimerSequenceError('计时事件缺少时间戳')
    if not events or len(events)%2:
        raise TimerSequenceError('计时事件缺失或不成对')
    windows = []
    for i in range(0,len(events),2):
        start,on = events[i]
        end,off = events[i+1]
        if on!=0 or off not in (1,4) or start>=end or (windows and windows[-1][1]>start):
            raise TimerSequenceError('计时事件顺序异常')
        windows.append((start,end))
    return windows


def coverage(times,windows,details=False):
    if any(b<a for a,b in zip(times,times[1:])):
        raise ValueError('位置时间倒序')
    # 将时间投影到仅含计时期间的轴，暂停中取得的位置不参与计算。
    cursor = 0
    elapsed = 0
    timeline = [0]
    for start,end in windows:
        while cursor<len(times) and times[cursor]<=end:
            if times[cursor]>=start:
                timeline.append(elapsed+times[cursor]-start)
            cursor+=1
        elapsed+=end-start
    timeline.append(elapsed)
    gaps = [b-a for a,b in zip(timeline,timeline[1:])]
    stats = dict(timer_gps=len(timeline)-2,max_gap_s=max(gaps)/1000,
                 over_5s=sum(g>5000 for g in gaps))
    if details:
        stats['gaps_ms'] = dict(sorted(Counter(gaps).items()))
    return stats


def prefix_coverage(times,windows,seconds):
    """从首次启动开始取相同墙钟时长，截断末段，扣除其中的暂停。"""
    end = windows[0][0]+seconds*1000
    if seconds<=0 or end>windows[-1][1]:
        raise ValueError('对照窗口超过活动范围')
    spans = [(a,min(b,end)) for a,b in windows if a<end]
    return dict(wall_s=seconds,timer_window_s=sum(b-a for a,b in spans)/1000,
                **coverage(times,spans,details=True))


def after_coverage(times,windows,seconds):
    """从指定墙钟偏移开始统计计时窗口，保留至活动结束。"""
    start = windows[0][0]+seconds*1000
    if seconds<0 or start>=windows[-1][1]:
        raise ValueError('复核起点超过活动范围')
    spans = [(max(a,start),b) for a,b in windows if b>start]
    return dict(from_s=seconds,timer_window_s=sum(b-a for a,b in spans)/1000,
                **coverage(times,spans,details=True))


def distance_m(a,b):
    lat,lon = map(math.radians,a)
    y,x = map(math.radians,b)
    hav = math.sin((y-lat)/2)**2+math.cos(lat)*math.cos(y)*math.sin((x-lon)/2)**2
    return 12742000*math.asin(min(1,math.sqrt(hav)))


def reference_points(path):
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as exc:
        raise ValueError('无法读取参考 GPX') from exc
    if root.tag.split('}')[-1]!='gpx':
        raise ValueError('请提供 GPX 文件')
    segments = root.findall('.//{*}trkseg')
    if len(segments)!=1:
        raise ValueError('请提供单段 GPX 轨迹')
    try:
        route = [(float(p.attrib['lat']),float(p.attrib['lon'])) for p in segments[0].findall('{*}trkpt')]
    except (ValueError,KeyError) as exc:
        raise ValueError('参考轨迹坐标异常') from exc
    if len(route)<2 or any(not (-90<=lat<=90 and -180<=lon<=180) for lat,lon in route):
        raise ValueError('参考轨迹坐标异常')
    return route


def replay_stats(fixes,start,route):
    # 仅用于 1 Hz 等时间间隔回放。以首次启动计时为零点，保留暂停时间和起始异常点。
    errors = []
    for timestamp,lat,lon in fixes:
        index = round((timestamp-start)/1000)
        if 0<=index<len(route):
            errors.append(distance_m((lat,lon),route[index]))
    if not errors:
        raise ValueError('无可对齐的定位记录')
    return dict(compared=len(errors),outside=len(fixes)-len(errors),
                p95_m=round(sorted(errors)[math.ceil(.95*len(errors))-1],2),
                max_m=round(max(errors),2),over_30m=sum(e>30 for e in errors))


_Sample = namedtuple('_Sample', 'timestamp position_lat position_long distance heart_rate cadence name developer_count developer_value altitude enhanced_altitude',
                     defaults=('record',0,False,None,None))


def _compact_messages(data):
    """用于分段复核和双解码校验。读完一条 record 后只保留复核所需值。"""
    from fit_tool.fit_file import FitFile
    from io import BytesIO

    stream = BytesIO(data)
    for row in FitFile.iter_stream(stream):
        if row.is_definition:
            continue
        m = row.message
        if m.name=='record':
            yield _Sample(m.timestamp,m.position_lat,m.position_long,m.distance,m.heart_rate,m.cadence,
                          altitude=m.altitude,enhanced_altitude=m.enhanced_altitude,
                          developer_count=len(m.developer_fields),
                          developer_value=any(f.has_value() for f in m.developer_fields))
        else:
            yield m
    # 流式接口只解码首个 FIT 段。不得静默忽略附加的活动或尾部数据。
    if stream.tell()!=len(data):
        raise ValueError('单次活动后存在额外 FIT 段或尾部数据')


def decode_activity(data, *, compact=False):
    """校验并解码单次活动。时间窗由调用方另行严格核验。"""
    from fit_tool.fit_file import FitFile
    from fit_tool.utils.crc import crc16
    if len(data)<14 or crc16(data)!=0:
        raise ValueError('FIT CRC 校验失败')
    messages = (list(_compact_messages(data)) if compact else
                [r.message for r in FitFile.from_bytes(data).records if not r.is_definition])
    sessions = [m for m in messages if m.name=='session']
    if len(sessions)!=1 or sum(m.name=='activity' for m in messages)!=1:
        raise ValueError('仅支持包含一个 session 的单次活动')
    events = [(m.timestamp,m.event_type) for m in messages if m.name=='event' and m.event==0]
    return messages,events


def read_activity(path, *, compact=False):
    data = path.read_bytes()
    messages,events = decode_activity(data,compact=compact)
    return len(data),messages,events,timer_windows(events)


def timed_records(records,windows):
    """按事件窗口筛选原始 record，暂停期间的传感器记录不计入。"""
    i = 0
    previous = None
    for record in records:
        t = record.timestamp
        if t is None or (previous is not None and t<previous):
            raise ValueError('活动记录时间缺失或倒序')
        previous = t
        while i<len(windows) and windows[i][1]<t:
            i += 1
        if i<len(windows) and windows[i][0]<=t:
            yield record


def recording_seconds(records,windows):
    """只核对各计时段严格内部的整秒，起停边界另计。实际 FIT 时间戳为整秒。"""
    if any(t%1000 for span in windows for t in span):
        raise ValueError('计时事件未对齐到整秒')
    edges = {t for span in windows for t in span}
    slots = sum(max(0,(b-a)//1000-1) for a,b in windows)
    observed = {}
    boundary = active = 0
    for record in timed_records(records,windows):
        t = record.timestamp
        active += 1
        if t%1000:
            raise ValueError('运动记录未对齐到整秒')
        if t in edges:
            boundary += 1
            continue
        flags = observed.setdefault(t,[False,False])
        flags[0] |= record.position_lat is not None and record.position_long is not None
        flags[1] |= (record.heart_rate or 0)>0
    return dict(interior_s=slots,recorded_s=len(observed),missing_record_s=slots-len(observed),
                recorded_without_position_s=sum(not gps for gps,hr in observed.values()),
                recorded_without_hr_s=sum(not hr for gps,hr in observed.values()),
                duplicate_records=active-boundary-len(observed),boundary_records=boundary,
                outside_records=len(records)-active)


def timer_segments(active, windows):
    """逐段核对计时内的记录和定位，不会把暂停两侧的空档拼在一起。"""
    from bisect import bisect_left, bisect_right

    origin = windows[0][0]
    # 同秒重复写入只占一个格。即使另有记录没有位置，也保留已写入的定位。
    seconds = {}
    for row in active:
        valid = row.position_lat is not None and row.position_long is not None
        if valid or row.timestamp not in seconds:
            seconds[row.timestamp] = 'P' if valid else 'R'
    times = list(seconds)
    result = []
    for i,(start,end) in enumerate(windows):
        inside = times[bisect_left(times,start):bisect_right(times,end)]
        fixes = [t for t in inside if seconds[t]=='P']
        # 计时边界仅供计算到首末定位的时长。没有任何定位时首尾等待均未知。
        ticks = [start,*fixes,end]
        gaps = [(b-a)/1000 for a,b in zip(ticks,ticks[1:])]
        limit = min(12,(end-start)//1000)
        def strip(left):
            return ''.join(seconds.get(left+j*1000,'-') for j in range(limit+1))

        result.append(dict(window=i+1,start_s=(start-origin)/1000,end_s=(end-origin)/1000,
                           record_seconds=len(inside),position_seconds=len(fixes),
                           first_delay_s=(fixes[0]-start)/1000 if fixes else None,
                           last_delay_s=(end-fixes[-1])/1000 if fixes else None,
                           max_gap_s=max(gaps),over_5s=sum(g>5 for g in gaps),
                           start_strip=strip(start),end_strip=strip(end-limit*1000),
                           shared_start=bool(i and windows[i-1][1]==start),
                           shared_end=i+1<len(windows) and windows[i+1][0]==end))
    return result


def gap_distances(rows, start, end):
    """同一计时段内的两端位移和记录里程变化。缺测位置不插值，不推断是否静止。"""
    left = [r for r in rows if r.timestamp == start and
            r.position_lat is not None and r.position_long is not None]
    right = [r for r in rows if r.timestamp == end and
             r.position_lat is not None and r.position_long is not None]
    if len(left) != 1 or len(right) != 1:
        return {}
    a, b = left[0], right[0]
    meters = distance_m((a.position_lat, a.position_long), (b.position_lat, b.position_long))
    result = dict(displacement_m=round(meters, 2))
    values = [getattr(r, 'distance', None) for r in rows]
    known = [d for d in values if d is not None]
    # 首尾同一秒若有额外的无坐标记录，无法确定应选哪一个里程值。
    if (rows[1].timestamp != start and rows[-2].timestamp != end
            and values[0] is not None and values[-1] is not None
            and all(math.isfinite(d) and d >= 0 for d in known)
            and all(x <= y for x, y in zip(known, known[1:]))):
        result['recorded_delta_m'] = round(values[-1]-values[0], 2)
    return result


def repeated_positions(active, windows):
    """逐秒、每秒仅一条 record、坐标完全不变超过五秒。不能跨暂停或缺测推断。"""
    from bisect import bisect_left, bisect_right

    origin = windows[0][0]
    stamps = [r.timestamp for r in active]
    result = []

    def finish(start, stop, window):
        if start is None or stop-start < 7:
            return
        rows = active[start:stop]
        first, last = rows[0].timestamp, rows[-1].timestamp
        delta = gap_distances(rows, first, last).get('recorded_delta_m')
        result.append(dict(window=window, start_s=(first-origin)/1000, end_s=(last-origin)/1000,
                           timer_s=(last-first)/1000, records=len(rows), recorded_delta_m=delta))

    for window, (lo, hi) in enumerate(windows, 1):
        left, right = bisect_left(stamps,lo), bisect_right(stamps,hi)
        start = None
        for i in range(left,right):
            row = active[i]
            t = stamps[i]
            valid = (row.position_lat is not None and row.position_long is not None
                     and (i==left or stamps[i-1]!=t) and (i+1==right or stamps[i+1]!=t))
            if start is not None and (not valid or t-stamps[i-1]!=1000
                    or row.position_lat!=active[start].position_lat
                    or row.position_long!=active[start].position_long):
                finish(start,i,window)
                start = None
            if valid and start is None:
                start = i
        finish(start,right,window)
    return result


def position_gaps(active, windows):
    """列出超过 5 秒的计时定位间隙。输入按时间排序且已排除暂停记录。"""
    from bisect import bisect_left, bisect_right

    start = windows[0][0]
    end = windows[-1][1]
    stamps = [m.timestamp for m in active]
    previous = start
    previous_elapsed = 0
    i = 0
    paused = 0
    gaps = []
    for record in [*active, None]:
        if record is None:
            t = end
        elif record.position_lat is None or record.position_long is None:
            continue
        else:
            t = record.timestamp
        while t > windows[i][1]:
            paused += windows[i+1][0] - windows[i][1]
            i += 1
        elapsed = t - start - paused
        gap = elapsed - previous_elapsed
        if gap > 5000:
            inside = active[bisect_right(stamps,previous):bisect_left(stamps,t)]
            gaps.append(dict(start_s=(previous-start)/1000, end_s=(t-start)/1000,
                             timer_s=gap/1000, paused_s=(t-previous-gap)/1000,
                             records_inside=len(inside),
                             heart_inside=sum((m.heart_rate or 0)>0 for m in inside),
                             cadence_inside=sum((m.cadence or 0)>0 for m in inside)))
            if windows[i][0] <= previous and t <= windows[i][1]:
                rows = active[bisect_left(stamps, previous):bisect_right(stamps, t)]
                gaps[-1].update(gap_distances(rows, previous, t))
        previous = t
        previous_elapsed = elapsed
    return gaps


def observed_parts(running,lost):
    """按观察到的失锁边界切开计时段。两种区间须按相对秒数排序。"""
    previous = 0
    for a,b in lost:
        if not (previous<=a<b<=running[-1][1]):
            raise ValueError('失锁观察须在本次活动内、时长为正且互不重叠')
        previous = b

    # 先去掉暂停时间。跨暂停或失锁分割出的多个短段不能拼成一个连续间隙。
    parts = []
    i = 0
    for lo,hi in running:
        cursor = lo
        while i<len(lost) and lost[i][0]<hi:
            a,b = lost[i]
            if cursor<a:
                parts.append((cursor,a,False))
            if b>cursor:
                parts.append((max(cursor,a),min(hi,b),True))
                cursor = min(hi,b)
            if b>hi:
                break
            i += 1
        if cursor<hi:
            parts.append((cursor,hi,False))
    return parts


def gap_context(gaps,windows,fix_times,losses=()):
    """将现场观察到的失锁时段与活动间隙求交。只计算计时中的重叠，不推断原因。"""
    origin = windows[0][0]
    running = [((a-origin)/1000,(b-origin)/1000) for a,b in windows]
    # 首尾间隔即使不足 5 秒也单列。暂停期间的坐标不能补齐计时段。
    from bisect import bisect_left,bisect_right
    first = last = None
    elapsed = 0
    head = last_at = None
    for start,end in windows:
        lo = bisect_left(fix_times,start)
        hi = bisect_right(fix_times,end)
        if lo<hi:
            if first is None:
                first = fix_times[lo]
                head = (elapsed+first-start)/1000
            last = fix_times[hi-1]
            last_at = elapsed+last-start
        elapsed += end-start
    if first is None:
        raise ValueError('计时期间无位置，无法核对首尾')
    edges = dict(first_s=(first-origin)/1000,last_s=(last-origin)/1000,
                 head_timer_s=head,tail_timer_s=(elapsed-last_at)/1000)
    lost = sorted(losses)
    parts = observed_parts(running,lost)
    details = []
    i = 0
    for g in gaps:
        a,b = g['start_s'],g['end_s']
        while i<len(parts) and parts[i][1]<=a:
            i += 1
        j = i
        total = longest = 0
        while j<len(parts) and parts[j][0]<b:
            left,right,observed = parts[j]
            seconds = min(b,right)-max(a,left)
            if observed:
                total += seconds
            else:
                longest = max(longest,seconds)
            j += 1
        edge = 'between_fixes'
        if a==0 and first!=origin:
            edge = 'start_to_fix'
        elif b==running[-1][1] and last!=windows[-1][1]:
            edge = 'fix_to_stop'
        details.append(dict(start_s=a,end_s=b,kind=edge,loss_overlap_s=round(total,3),
                            longest_other_s=round(longest,3),
                            records_inside=g['records_inside']))
    return dict(edges=edges,observed_losses_s=lost,details=details)


def sensor_coverage(records,windows):
    """独立统计各传感器，避免 GPS 空白掩盖心率或步频。"""
    active = list(timed_records(records,windows))
    result = dict(timer_records=len(active))
    for key in ('heart_rate','cadence'):
        times = [m.timestamp for m in active if (getattr(m,key) or 0)>0]
        stats = coverage(times,windows)
        count = stats.pop('timer_gps')
        result[key] = dict(samples=count,missing_records=len(active)-count,**stats)
    return result


def heart_summary(session,laps,active):
    """保留摘要与逐条证据的区别。零、缺省值和无效字节均不能作为心率样本。"""
    def positive(bpm):
        return bpm if bpm is not None and 0<bpm<255 else None
    def fields(msg):
        return [positive(getattr(msg,name,None)) for name in ('avg_heart_rate','max_heart_rate')]
    average,maximum = fields(session)
    lap_count = sum(any(fields(lap)) for lap in laps)
    values = [v for m in active if (v:=positive(m.heart_rate)) is not None]
    return dict(session_avg=average,session_max=maximum,laps_with_hr=lap_count,
                positive_records=len(values),record_max=max(values,default=None),
                summary_only=not values and bool(average or maximum or lap_count))


def lap_summary(laps,session):
    """比较 FIT 圈次和 session。按原始字段精度给每圈及总计各留一个最小刻度。"""
    declared = session.num_laps
    result = dict(declared=declared,observed=len(laps),count_ok=declared==len(laps) and bool(laps))
    spans = [(m.start_time,m.timestamp) for m in laps]
    result['ordered'] = bool(spans) and all(a is not None and b is not None and a<=b for a,b in spans)
    if result['ordered']:
        result['ordered'] = all(a<=c and b<=d for (a,b),(c,d) in zip(spans,spans[1:]))
    for name,key,precision in (('total_timer_time','timer_s',3),('total_distance','distance_m',2)):
        values = [getattr(m,name) for m in laps]
        total = getattr(session,name)
        diff = None
        if values and all(v is not None and math.isfinite(v) and v>=0 for v in [total,*values]):
            diff = round(sum(values)-total,precision)
        result[key+'_delta'] = diff
        result[key+'_ok'] = diff is not None and abs(diff)<=(len(laps)+1)/10**precision
    return result


def duration_sources(laps, session, activity):
    """交叉检查单项目 FIT 的毫秒级时长。整秒时间戳另由 event_timeline 复核。"""
    def millis(value):
        if value is None or not math.isfinite(value) or value < 0:
            return None
        return round(value*1000)

    def paused(message):
        elapsed = millis(message.total_elapsed_time)
        timer = millis(message.total_timer_time)
        if elapsed is not None and timer is not None:
            return elapsed-timer

    issues = []
    durations = [paused(lap) for lap in laps]
    session_pause = paused(session)
    total_delta = None
    if not laps or session_pause is None or None in durations:
        issues.append('分圈或活动摘要缺少有效时长，无法比较累计暂停')
    else:
        if session_pause < 0 or min(durations) < 0:
            issues.append('分圈或活动摘要的净计时超过经过时长')
        total_delta = sum(durations)-session_pause
        # 每次相减使用两个毫秒字段，各允许一个最小刻度。
        if abs(total_delta) > 2*(len(laps)+1):
            issues.append('各圈暂停时长合计与活动摘要不符')
    activity_time = millis(activity.total_timer_time)
    session_time = millis(session.total_timer_time)
    timer_delta = None
    if activity_time is not None and session_time is not None:
        timer_delta = activity_time-session_time
        if abs(timer_delta) > 2:
            issues.append('activity 与 session 的净计时不符')
    return dict(lap_pauses_ms=durations, session_pause_ms=session_pause,
                lap_sum_minus_session_ms=total_delta, activity_minus_session_ms=timer_delta,
                issues=issues)


def event_timeline(laps, windows):
    """用分圈时间和计时区间独立推算每圈计时，不使用活动的汇总计时。"""
    origin = windows[0][0]
    actions = []
    issues = []
    for (_,stop),(resume,_) in zip(windows,windows[1:]):
        actions.extend([('pause',stop),('resume',resume)])
    previous = origin
    indices = []
    checks = []
    for n,lap in enumerate(laps,1):
        a,b = lap.start_time,lap.timestamp
        idx = lap.message_index
        if idx is not None:
            # FIT message_index 的低 12 位表示编号，其余位含标志。
            indices.append(idx & 0xfff)
        if a is None or b is None or a>b:
            issues.append(f'第 {n} 圈起止时间无效')
            continue
        if abs(a-previous)>1000:
            issues.append(f'第 {n} 圈开始与前一边界不连续')
        previous = b
        if lap.lap_trigger in (0,2):
            actions.append(('manual' if lap.lap_trigger==0 else 'distance',b))
            if not any(start-1000<=b<=end+1000 for start,end in windows):
                issues.append(f'第 {n} 圈触发时间在计时区间外')
        if lap.lap_trigger==7 and n!=len(laps):
            issues.append(f'第 {n} 圈提前出现结束圈')
        durations = [min(b,end)-max(a,start) for start,end in windows if start<b and end>a]
        timer = sum(durations)/1000
        elapsed = (b-a)/1000
        # 起止位置各允许 1 秒量化误差。跨暂停时每次再允许 1 秒。
        tolerance = 2+max(0,len(durations)-1)
        for label,value,expected,limit in [('经过',lap.total_elapsed_time,elapsed,2),
                                           ('计时',lap.total_timer_time,timer,tolerance)]:
            if value is None or not math.isfinite(value) or value<0 or abs(expected-value)>limit:
                issues.append(f'第 {n} 圈{label}时长缺失或与事件不符')
        if (lap.total_elapsed_time is not None and lap.total_timer_time is not None
                and lap.total_timer_time>lap.total_elapsed_time):
            issues.append(f'第 {n} 圈计时超过经过时长')
        checks.append(dict(lap=n,start_s=(a-origin)/1000,end_s=(b-origin)/1000,
                           timer_window_s=timer,tolerance_s=tolerance))
    if not laps or abs(previous-windows[-1][1])>1000:
        issues.append('最后一圈与停止计时不一致')
    if indices and (len(indices)!=len(laps) or any((a+1)%4096!=b for a,b in zip(indices,indices[1:]))):
        issues.append('分圈编号缺失、重复或不连续')
    actions.append(('stop',windows[-1][1]))
    return dict(issues=issues,intervals=checks,
                actions=[dict(kind=k,at_s=(t-origin)/1000)
                         for k,t in sorted(actions,key=lambda item:item[1])])


def event_samples(records, windows, actions):
    """每次操作只查所在计时段内的 record。与事件同秒的样本另列，不猜发生先后。"""
    from bisect import bisect_left, bisect_right

    origin = windows[0][0]
    fields = {'position': [], 'heart_rate': [], 'cadence': []}
    for r in timed_records(records, windows):
        if r.position_lat is not None and r.position_long is not None:
            fields['position'].append(r.timestamp)
        for key in ('heart_rate', 'cadence'):
            if (getattr(r, key) or 0) > 0:
                fields[key].append(r.timestamp)

    def around(times, t, lo, hi):
        a, b = bisect_left(times, t), bisect_right(times, t)
        before = times[a-1] if a and times[a-1] >= lo else None
        after = times[b] if b < len(times) and times[b] <= hi else None
        return dict(before_s=(t-before)/1000 if before is not None else None,
                    at_count=b-a, after_s=(after-t)/1000 if after is not None else None)

    rows = []
    for action in [dict(kind='start', at_s=0), *actions]:
        kind = action['kind']
        t = origin+round(action['at_s']*1000)
        spans = [(i, lo, hi) for i, (lo, hi) in enumerate(windows, 1) if lo <= t <= hi
                 and (kind not in ('pause', 'stop') or t == hi)
                 and (kind not in ('start', 'resume') or t == lo)]
        row = dict(action)
        rows.append(row)
        if len(spans) != 1:
            # 同秒暂停恢复时，夹在两段之间的分圈无法唯一分配。
            row['window'] = None
            continue
        row['window'], lo, hi = spans[0]
        for name, times in fields.items():
            row[name] = around(times, t, lo, hi)
    return rows


def end_point(message):
    if message is None:
        return None
    lat,lon = message.end_position_lat,message.end_position_long
    if lat is None or lon is None:
        return None
    if not (-90<=lat<=90 and -180<=lon<=180):
        raise ValueError('FIT 摘要终点坐标越界')
    return lat,lon


def separation(a,b):
    if a is not None and b is not None:
        return round(distance_m(a,b),2)
    return None


def position_steps(active, windows, laps):
    """筛查短时间内的大位移，不据此修正位置或认定失锁。时间仅相对启动。"""
    from bisect import bisect_left

    origin = windows[0][0]
    stops = [end for _,end in windows]
    def same_window(a,b):
        i = bisect_left(stops,a)
        return i<len(windows) and windows[i][0]<=a<=b<=stops[i]

    # 以 6 米/秒作为越野参考速度，另留 15 米定位余量。分圈同秒也留一秒。
    speed, margin = 6, 15
    def limit(dt):
        return margin+speed*max(1,dt)

    # 同秒多条有效定位无法判定先后，不能越过冲突点连接前后位置。
    fixes = [(i,m) for i,m in enumerate(active)
             if m.position_lat is not None and m.position_long is not None]
    counts = Counter(m.timestamp for _,m in fixes)
    checked = 0
    jumps = []
    for (i,a),(j,b) in zip(fixes,fixes[1:]):
        t,u = a.timestamp,b.timestamp
        dt = (u-t)/1000
        if not 0<dt<=5 or counts[t]!=1 or counts[u]!=1 or not same_window(t,u):
            continue
        checked += 1
        d = distance_m((a.position_lat,a.position_long),(b.position_lat,b.position_long))
        if d>limit(dt):
            # 和长间隔使用相同的累计里程检查。同秒另有无位置记录时不选取里程。
            left = i-1 if i and active[i-1].timestamp==t else i
            right = j+2 if j+1<len(active) and active[j+1].timestamp==u else j+1
            jumps.append(dict(start_s=(t-origin)/1000,end_s=(u-origin)/1000,
                              limit_m=limit(dt),**gap_distances(active[left:right],t,u)))

    splits = []
    for n,(a,b) in enumerate(zip(laps,laps[1:]),1):
        t,u = a.timestamp,b.start_time
        end = end_point(a)
        lat,lon = b.start_position_lat,b.start_position_long
        start = None
        if lat is not None and lon is not None:
            if not (-90<=lat<=90 and -180<=lon<=180):
                raise ValueError('FIT 分圈起点坐标越界')
            start = (lat,lon)
        row = dict(lap=n,trigger=a.lap_trigger,end_s=None if t is None else (t-origin)/1000,
                   next_start_s=None if u is None else (u-origin)/1000,
                   displacement_m=separation(end,start))
        if t is None or u is None or not 0<=u-t<=1000:
            row['status'] = 'time'
        elif not same_window(t,u):
            row['status'] = 'pause'
        elif end is None or start is None:
            row['status'] = 'missing'
        else:
            row['limit_m'] = limit((u-t)/1000)
            row['status'] = 'jump' if distance_m(end,start)>row['limit_m'] else 'within'
        splits.append(row)
    return dict(reference_mps=speed,margin_m=margin,checked_pairs=checked,
                duplicate_fix_seconds=sum(v>1 for v in counts.values()),jumps=jumps,splits=splits)


def lap_positions(laps,session):
    """只比较 FIT 内部坐标。保留所有完全相同的圈次，不按最近距离猜测。"""
    target = end_point(session)
    points = [end_point(lap) for lap in laps]
    missing = [i for i,p in enumerate(points,1) if p is None]
    matches = [i for i,p in enumerate(points,1) if p is not None and p==target]
    if target is None or not points:
        status = 'unavailable'
    elif missing:
        status = 'incomplete'
    elif not matches:
        status = 'different'
    elif len(matches)>1:
        status = 'repeated'
    elif matches[0]==len(points):
        status = 'last'
    else:
        status = 'earlier'
    return dict(status=status,matching_laps=matches,missing_laps=missing,
                session_distances_m=[separation(p,target) for p in points])


def end_trace(positions,checks,laps,active,windows):
    """摘要只命中较早圈时，单列最后一次命中之后的独立证据，不把位置重复解释为丢点。"""
    matches = positions['matching_laps']
    if (not matches or positions['missing_laps'] or len(laps) in matches):
        return None
    index = matches[-1]
    row = dict(last_match=index,remaining_laps=len(laps)-index,
               elapsed_s=None,timer_s=None,positions=None,max_departure_m=None,lap_distance_m=None)
    boundary = laps[index-1].timestamp
    stop = windows[-1][1]
    if (not checks['ordered'] or not checks['count_ok'] or boundary is None
            or not windows[0][0]<=boundary<=stop):
        return row
    target = end_point(laps[index-1])
    # 同一秒的记录可能在按键之前。active 已经排除了暂停区间及计时范围外的样本。
    distances = [distance_m(target,(r.position_lat,r.position_long)) for r in active
                 if r.timestamp>boundary and r.position_lat is not None and r.position_long is not None]
    running = sum(max(0,b-max(a,boundary)) for a,b in windows)
    row.update(elapsed_s=(stop-boundary)/1000,timer_s=running/1000,positions=len(distances),
               max_departure_m=round(max(distances),2) if distances else None)
    if checks['distance_m_ok']:
        row['lap_distance_m'] = round(sum(lap.total_distance for lap in laps[index:]),2)
    return row


def end_issues(fit):
    if fit.get('end_trace') is not None:
        return ['活动摘要终点仅重合于较早分圈，未与末圈重合，请复核其后的定位与里程']
    return []


def marker_issues(fit):
    """单次复核和批量户外复核共用独立标记规则。"""
    issues = []
    if not fit['ends_ok']:
        issues.append('起点或终点偏差超过 30 米')
    finish = fit.get('finish',{})
    for key,label in [('lap_to_marker_m','末圈'),('session_to_marker_m','活动摘要')]:
        delta = finish.get(key)
        outside = fit.get('marker_exceeded',{}).get(key,delta is not None and delta>30)
        if outside:
            issues.append(label+'终点距独立标记超过 30 米，请核对逐点位置与摘要')
    return issues


def finish_summary(active,laps,session,stop,marker=None):
    """独立核对逐点位置、末圈和活动摘要。只输出距离和相对时间。"""
    def offset(message):
        if message is not None and message.timestamp is not None:
            return (message.timestamp-stop)/1000
        return None

    record = next(m for m in reversed(active)
                  if m.position_lat is not None and m.position_long is not None)
    fix = record.position_lat,record.position_long
    last = laps[-1] if laps else None
    lap_end = end_point(last)
    session_end = end_point(session)
    delta = None
    if session.total_distance is not None and record.distance is not None:
        delta = round(session.total_distance-record.distance,2)
    result = dict(lap_minus_stop_s=offset(last),session_minus_stop_s=offset(session),
                  distance_after_fix_m=delta,record_to_lap_m=separation(fix,lap_end),
                  record_to_session_m=separation(fix,session_end),
                  lap_to_session_m=separation(lap_end,session_end),
                  first_lap_to_session_m=separation(end_point(laps[0]),session_end)
                  if len(laps)>1 else None)
    if marker is not None:
        result.update(lap_to_marker_m=separation(lap_end,marker),
                      session_to_marker_m=separation(session_end,marker))
    return result


def inspect(path,markers=None,replay=None,prefix=None,after=None,*,source_batch=None,losses=(),capture=None,reference=None):
    size,messages,events,windows = read_activity(path,compact=True)
    lap_records = [m for m in messages if m.name=='lap']
    laps = [m.lap_trigger for m in lap_records]
    records = [m for m in messages if m.name=='record']
    points = [(m.timestamp,m.position_lat,m.position_long) for m in records
              if m.position_lat is not None and m.position_long is not None]
    if any(t is None or not (-90<=lat<=90 and -180<=lon<=180) for t,lat,lon in points):
        raise ValueError('FIT 位置或时间异常')
    times = [p[0] for p in points]
    session = next(m for m in messages if m.name=='session')
    sensors = sensor_coverage(records,windows)
    result = dict(bytes=size,crc=True,elapsed_s=session.total_elapsed_time,
                  timer_s=session.total_timer_time,timer_events=len(events),pauses=len(windows)-1,
                  manual_laps=laps.count(0),distance_laps=laps.count(2),records=len(records),
                  hr_samples=sensors['heart_rate']['samples'],sensors=sensors,
                  **coverage(times,windows))
    if not result['timer_gps'] or not 0<result['timer_s']<=result['elapsed_s']:
        raise ValueError('计时或有效坐标缺失')
    if source_batch is not None:
        result['source'] = source_batch.add(messages,windows)
    result['recording_seconds'] = recording_seconds(records,windows)
    active = list(timed_records(records,windows))
    result['heart_summary'] = heart_summary(session,lap_records,active)
    if capture is not None:
        capture(active,windows)
    result['timer_segments'] = timer_segments(active,windows)
    result['position_gaps'] = position_gaps(active,windows)
    result['position_steps'] = position_steps(active,windows,lap_records)
    result['repeated_positions'] = repeated_positions(active,windows)
    if reference is not None:
        from tools.reference_track import compare
        result['reference'] = compare(reference,active,windows,result)
    result['gap_context'] = gap_context(result['position_gaps'],windows,times,losses)
    result['distance_m'] = session.total_distance
    result['lap_check'] = lap_summary(lap_records,session)
    activity = next(m for m in messages if m.name=='activity')
    result['duration_sources'] = duration_sources(lap_records,session,activity)
    result['timeline'] = event_timeline(lap_records,windows)
    result['event_samples'] = event_samples(records,windows,result['timeline']['actions'])
    result['laps'] = [dict(trigger=m.lap_trigger,distance_m=m.total_distance,timer_s=m.total_timer_time)
                      for m in lap_records]
    result['timer_window_s'] = sum(b-a for a,b in windows)/1000
    if prefix is not None:
        result['prefix'] = prefix_coverage(times,windows,prefix)
    if after is not None:
        since = windows[0][0]+after*1000
        result['after'] = after_coverage(times,windows,after)
        result['after']['timer_events'] = [dict(offset_s=(t-windows[0][0])/1000,kind=k)
                                           for t,k in events if t>=since]
        result['after']['manual_at_s'] = [(m.timestamp-windows[0][0])/1000 for m in lap_records
                                           if m.lap_trigger==0 and m.timestamp is not None and m.timestamp>=since]
        suffix = [(max(a,since),b) for a,b in windows if b>since]
        result['after']['sensors'] = sensor_coverage(records,suffix)
    marker = None
    if markers or replay:
        fixes = [(m.timestamp,m.position_lat,m.position_long) for m in active
                 if m.position_lat is not None and m.position_long is not None]
        if markers:
            route = reference_points(markers)
            first = distance_m(fixes[0][1:],route[0])
            marker = route[-1]
            last = distance_m(fixes[-1][1:],marker)
            # 比较未舍入值，避免 30.004 米显示为 30.00 后被判在范围内。
            result['marker_exceeded'] = {}
            for key,message in (('lap_to_marker_m',lap_records[-1] if lap_records else None),
                                ('session_to_marker_m',session)):
                position = end_point(message)
                if position is not None:
                    result['marker_exceeded'][key] = distance_m(position,marker)>30
            result.update(first_m=round(first,2),last_m=round(last,2),ends_ok=max(first,last)<=30)
        if replay:
            result['replay'] = replay_stats(fixes,windows[0][0],reference_points(replay))
    result['lap_positions'] = lap_positions(lap_records,session)
    trace = end_trace(result['lap_positions'],result['lap_check'],lap_records,active,windows)
    if trace is not None:
        result['end_trace'] = trace
    result['finish'] = finish_summary(active,lap_records,session,windows[-1][1],marker)
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fit',type=Path)
    parser.add_argument('--heart',action='store_true',help='要求计时期间存在正值心率样本')
    parser.add_argument('--pause',action='store_true',help='本次手动执行了暂停并恢复')
    parser.add_argument('--lap',action='store_true',help='本次手动分圈')
    parser.add_argument('--auto-lap',action='store_true',help='要求检出距离自动分圈')
    parser.add_argument('--check-summary',action='store_true',help='摘要终点仅重合于较早分圈时返回 1')
    parser.add_argument('--markers',type=Path,help='以独立实测 GPX 首尾点核对 30 米门槛')
    parser.add_argument('--reference',type=Path,help='按绝对时间核对同步记录的独立 GPX')
    parser.add_argument('--replay',type=Path,help='模拟器 1 Hz GPX，从计时启动时刻对齐')
    parser.add_argument('--prefix',type=int,help='另统计前 N 秒内的计时位置间隙，供等长对照')
    parser.add_argument('--after',type=int,help='单独复核首次启动 N 秒后的计时、分圈和定位间隙')
    parser.add_argument('--lost',type=float,nargs=2,action='append',default=[],
                        metavar=('START','END'),help='失锁起止经过秒数，可重复提供，包含暂停时间')
    args = parser.parse_args()
    try:
        result = inspect(args.fit,args.markers,args.replay,args.prefix,args.after,losses=args.lost,reference=args.reference)
    except TimerSequenceError as error:
        parser.error(f'{error}。可用 python -m tools.fit_crosscheck --timer-events 复核原始事件')
    except (OSError,ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result,indent=2))
    if args.heart and not result['hr_samples']:
        parser.exit(1,'计时期间未检出有效心率样本\n')
    if args.pause and not result['pauses']:
        parser.exit(1,'未检出预期的暂停与恢复事件\n')
    if args.lap and not result['manual_laps']:
        parser.exit(1,'未检出预期的手动分圈\n')
    if args.auto_lap and not result['distance_laps']:
        parser.exit(1,'未检出距离自动分圈\n')
    issues = marker_issues(result) if args.markers else []
    if args.reference:
        issues.extend(result['reference']['issues'])
    if args.check_summary:
        issues.extend(end_issues(result))
    if issues:
        parser.exit(1,'。'.join(issues)+'\n')
    if result['duration_sources']['issues']:
        parser.exit(1,'活动时长有待复核项，请检查 duration_sources。\n')
