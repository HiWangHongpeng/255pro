"""香港跨块试验中只见于 FIT 的 18 个位置。两台模拟器颠倒快慢顺序复测。"""
from datetime import datetime, timedelta
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from bundle import digest
from tools.crossing_trial import LEAD, TAIL, load_reference

TAGS = {'fast-map':(1,3), 'slow-map':(3,1)}
MARKER = 200
BREAK = 5
REFERENCE = Path('docs/measurements/crossing/report.json')


def selection():
    if digest(REFERENCE)!='223a0fe1ad37fa337de66df1f3d5a2ff577c6ef2f43d5d713266dc961a712523':
        raise ValueError('历史缺口列表已改变')
    baseline = json.loads(REFERENCE.read_text())
    targets = baseline['analysis']['only_fit']
    ids = sorted({i+d for i in targets for d in (-1,0,1)})
    return baseline['program'],targets,ids


def order(ids, speeds):
    a,b = speeds
    return ([ids[0]]*LEAD + [i for i in ids for _ in range(a)]
            + [MARKER]*BREAK + [i for i in ids for _ in range(b)] + [ids[-1]]*TAIL)


def trajectory(path, indices):
    original = ET.parse(path).findall('.//{*}trkpt')[LEAD:-TAIL]
    root = ET.Element('gpx',version='1.1',creator='FR255 Pro tempo',
                      xmlns='http://www.topografix.com/GPX/1/1')
    segment = ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
    for i,index in enumerate(indices):
        p = original[index]
        pt = ET.SubElement(segment,'trkpt',lat=p.get('lat'),lon=p.get('lon'))
        ET.SubElement(pt,'ele').text = p.findtext('{*}ele')
        ET.SubElement(pt,'time').text = (datetime(2025,1,1)+timedelta(seconds=i)).isoformat()+'Z'
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)


def prepare(folder):
    load_reference(folder)
    program,_,ids = selection()
    if digest(folder/'map.prg')!=program:
        raise ValueError('请用上轮普通字段复测')
    for tag,speeds in TAGS.items():
        seq = order(ids,speeds)
        raw = trajectory(folder/'cross.gpx',seq)
        (folder/(tag.split('-')[0]+'.gpx')).write_bytes(raw)
    return len(seq)


def split(records, expected_ms):
    """只在本组证据中确实观测到分隔点后分段，不借用另一个时钟的切换时间。"""
    found = [i for i,r in enumerate(records) if r['index']==MARKER]
    if not found:
        raise ValueError('未观测到分隔点，不能区分两轮位置')
    first,last = found[0],found[-1]
    if (any(r['index'] not in (MARKER,None) for r in records[first:last+1])
            or records[first]['ms']<expected_ms-3000
            or records[last]['ms']>expected_ms+BREAK*1000+3000):
        raise ValueError('分隔点不连续或偏离预计时间')
    return [records[:first],records[last+1:]], [records[i]['ms'] for i in (first,last)]


def fixes(path, reference):
    from tools.activity_fit import inspect, read_activity, timed_records
    from tools.crossing_trial import semicircles
    from tools.fit_crosscheck import check
    decoded = check(path)
    fit = inspect(path)
    _,messages,_,windows = read_activity(path,compact=True)
    # 精确比对 FIT 经度和纬度。两轮使用相同点号，同一轮内重复记录只算一次。
    keys = {tuple(p):i for i,p in enumerate(semicircles(reference))}
    if len(keys)!=len(reference):
        raise ValueError('原路线中有相同坐标，无法唯一匹配')
    records = (m for m in messages if m.name=='record')
    series = [dict(ms=m.timestamp-windows[0][0],index=keys.get((m.position_lat,m.position_long)))
              for m in timed_records(records,windows)
              if m.position_lat is not None and m.position_long is not None]
    return series,dict(decoded=decoded,positions=len(series),
                       **{k:fit[k] for k in ('crc','distance_m','timer_gps','max_gap_s','over_5s',
                                             'position_gaps','lap_check')})


def sequence(records):
    seq = []
    for row in records:
        i = row['index']
        if i is not None and (not seq or i!=seq[-1]):
            seq.append(i)
    return seq


def phase(frames, records, targets, ids):
    """每处检查前后两次切换。未观测、部分观测、前后完整三种情况分开。"""
    order_screen = sequence(frames)
    order_fit = sequence(records)
    for seen in (order_screen,order_fit):
        if not set(seen)<=set(ids):
            raise ValueError('观测到了本轮计划外的位置')
    # 两个端点须来自连续采集的帧，不能跨过无红点或无法识别的画面。
    steps = {(a['index'],b['index']) for a,b in zip(frames,frames[1:])}
    info = []
    for i in ids:
        pictures = [f for f in frames if f['index']==i]
        saved = [f['ms'] for f in records if f['index']==i]
        shot = pictures[0] if pictures else None
        pair = (i-1,i) in steps and (i,i+1) in steps
        info.append(dict(index=i,frame=shot['frame'] if shot else None,
                         first_ms=shot['ms'] if shot else None,
                         last_ms=pictures[-1]['ms'] if shot else None,
                         score=shot['score'] if shot else None,
                         frames=len(pictures),saved_ms=saved,
                         both_steps=pair if i in targets else None))
    matched = set(order_screen)
    recorded = set(order_fit)
    return dict(points=info,screen=len(matched),fit=len(recorded),
                missing_screen=sorted(set(ids)-matched),missing_fit=sorted(set(ids)-recorded),
                target_screen=len(matched.intersection(targets)),
                target_fit=len(recorded.intersection(targets)),
                target_both_steps=sum(p['both_steps'] is True for p in info),
                target_steps=sum(((i-1,i) in steps)+((i,i+1) in steps) for i in targets),
                screen_backwards=order_screen!=sorted(order_screen),
                fit_backwards=order_fit!=sorted(order_fit))


def assess(name, group):
    warnings = []
    for key,p in group['passes'].items():
        for prop,label in [('missing_screen','画面未确认'),('missing_fit','FIT 未确认')]:
            if p[prop]:
                warnings.append(f"{name} 每点 {key} 秒，{label} {len(p[prop])} 处")
        if p['target_steps']<36:
            warnings.append(f"{name} 每点 {key} 秒，{36-p['target_steps']} 次相邻切换未确认")
        if p['screen_backwards'] or p['fit_backwards']:
            warnings.append(f"{name} 每点 {key} 秒，有位置倒序")
    fit = group['activity']
    decoded = fit['decoded']
    if (decoded['issues'] or decoded['pauses'] or decoded['timer_events']!=2
            or decoded['laps']!=len(decoded['actions']['distance'])+1
            or not all(fit['lap_check'][k] for k in ('count_ok','ordered','timer_s_ok','distance_m_ok'))):
        warnings.append(name+' 计时或分圈待核对')
    if any(not decoded[k]['positive'] for k in ('heart_rate','cadence')):
        warnings.append(name+' 缺少有效心率或步频')
    if fit['over_5s']:
        warnings.append(name+' 有超过 5 秒的定位间隔')
    if group['unmatched_fixes']:
        warnings.append(name+' 有未能精确对应的 FIT 位置')
    if group['unmatched_after_lead']:
        warnings.append(f"{name} 起播 3 秒后有 {group['unmatched_after_lead']} 帧未确认定位")
    return warnings


def review(folder, output=None):
    from tools.ahead_trial import read_schedule
    from tools.activity_fit import reference_points
    from tools.crossing_trial import scan
    from tools.field_memory import measure
    rows,masks = load_reference(folder)
    program,targets,ids = selection()
    base = folder/'cross.gpx'
    reference = reference_points(base)[LEAD:-TAIL]
    if (folder/'map.prg').exists() and digest(folder/'map.prg')!=program:
        raise ValueError('程序与基准版本不符')
    if output:
        output.mkdir(parents=True,exist_ok=True)
    runs,starts,issues = {},[],[]
    seconds = len(order(ids,TAGS['fast-map']))
    plan = dict(start=-400,play=0,stop=seconds*1000,save=seconds*1000+400)
    for tag,speeds in TAGS.items():
        name = tag.split('-')[0]
        path = folder/(name+'.gpx')
        root = folder/tag
        seq = order(ids,speeds)
        if trajectory(base,seq)!=path.read_bytes():
            raise ValueError('输入次序或采样间隔不符')
        if root.with_suffix('.sha256').read_text().splitlines()!=[
                program+'  /tmp/f.prg',digest(path)+'  /tmp/a.gpx']:
            raise ValueError('容器程序或轨迹与基准不符')
        zero,actions,stamps = read_schedule(root.with_suffix('.ui'),'field',plan=plan,seconds=seconds)
        starts.append(zero)
        raw = list(scan(folder,stamps,masks,rows,tag=tag))
        # 只有存在红点且可靠匹配的图像可用于认定一次定位。保留未识别帧的原始评分。
        frames = [dict(f,index=f['index'] if f['red'] else None) for f in raw]
        records,fit = fixes(root.with_suffix('.fit'),reference)
        boundary = seq.index(MARKER)*1000
        visuals,view_cut = split(frames,boundary)
        tracks,fit_cut = split(records,boundary)
        passes = {str(speed):phase(visual,track,targets,ids)
                  for speed,visual,track in zip(speeds,visuals,tracks,strict=True)}
        runs[tag] = dict(passes=passes,activity=fit,gpx=digest(path),actions_ms=actions,
                         marker_screen_ms=view_cut,marker_fit_ms=fit_cut,frames=len(frames),
                         max_sample_gap_ms=max(b-a for a,b in zip(stamps,stamps[1:])),
                         unidentified=[dict(frame=f['frame'],ms=f['ms'],red=f['red'],
                                            background=f['index']) for f in raw
                                       if not f['red'] or f['index'] is None],
                         unmatched_frames=sum(f['index'] is None for f in frames),
                         unmatched_after_lead=sum(f['index'] is None for f in frames
                                                  if f['ms']>=LEAD*1000),
                         unmatched_fixes=sum(f['index'] is None for f in records))
        issues += assess('A' if tag=='fast-map' else 'B',runs[tag])
        if output:
            (output/(tag+'.json')).write_text(json.dumps(dict(frames=raw,records=records),
                                                         separators=(',',':'))+'\n')
    skew = max(starts)-min(starts)
    if skew>250 or len({g['activity']['decoded']['sha256'] for g in runs.values()})!=2:
        raise ValueError('回放起点相差超过 250 毫秒或 FIT 重复')
    memory = measure(folder,tuple(TAGS),seconds,output)
    for tag,m in memory.items():
        if m['unknown']:
            issues.append(tag+' 存在未核对的内存图案')
    return dict(program=program,targets=targets,indices=ids,runs=runs,skew_ms=skew,
                memory=memory,issues=issues)


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--screens',type=Path)
    parser.add_argument('--html',type=Path)
    args = parser.parse_args()
    data = review(args.folder,args.screens)
    if args.html:
        if args.html.suffix.lower()!='.html':
            parser.error('请指定 .html 文件名')
        from tools.tempo_report import render
        args.html.write_text(render(data,args.folder),encoding='utf-8')
    print(json.dumps(data,ensure_ascii=False,indent=2))
    if data['issues']:
        parser.exit(1,'存在待复核项，详见报告。\n')
