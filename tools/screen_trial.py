"""香港路线的 fr255 全屏压力回放。按模拟器像素独立识别路线画面和内存读数。"""
import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from zipfile import ZipFile

import numpy as np
from PIL import Image

from bundle import digest
from tools.activity_fit import reference_points
from tools.pause_trials import SAMPLE

INPUT = 'e499231a7607d6fa4cae6c759c04367db25339e008ce43880b2b71b66b35d27e'
COUNT = 144
# 固定 fr255 单字段画面。避开文字、剖面和位置红点。
Y,X = np.mgrid[-58:42,-109:110]
# Climbs.mc 在 (48,161) 起绘制 165×29 黑底剖面，覆盖部分路线。
KEEP = (X*X+Y*Y>49) & ~((Y>=31) & (X>=-82) & (X<=82))


def generate(source, path):
    if digest(source)!=SAMPLE:
        raise ValueError('请使用固定香港 GPX')
    root = ET.Element('gpx',version='1.1',creator='FR255Pro test',
                      xmlns='http://www.topografix.com/GPX/1/1')
    segment = ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
    for n,point in enumerate(ET.parse(source).findall('.//{*}trkpt')[::12]):
        child = ET.SubElement(segment,'trkpt',lat=point.get('lat'),lon=point.get('lon'))
        ET.SubElement(child,'ele').text = point.findtext('{*}ele')
        t = datetime(2025,1,1,tzinfo=timezone.utc)+timedelta(seconds=n)
        ET.SubElement(child,'time').text = t.isoformat().replace('+00:00','Z')
    ET.ElementTree(root).write(path,encoding='utf-8',xml_declaration=True)
    if digest(path)!=INPUT:
        raise ValueError('压力轨迹散列不符')


def reference(origin, gpx):
    """从编译前的位图读取青色路线，不使用运行时截图作模板。"""
    if digest(gpx)!=INPUT:
        raise ValueError('压力回放输入不符')
    text = (origin/'generated/Offline.mc').read_text()
    keys = re.findall(r'key==(-?\d+)\) \{ return vector .*?Rez.Drawables.b(\d+);',text)
    if len(keys)!=612 or len(dict(keys))!=612:
        raise ValueError('需使用香港普通路线的 612 块地图')
    tiles = {}
    for key,n in keys:
        image = np.asarray(Image.open(origin/f'tiles/b{n}.png').convert('RGB'))
        tiles[int(key)] = np.all(image==(0,255,255),axis=2)
    lon,lat,sx,sy = [float(re.search(r'const '+key+r'=([-\d.]+)d;',text)[1])
                     for key in ('LON','LAT','SX','SY')]
    masks = []
    for y,x in reference_points(gpx):
        # ox.toNumber() 对零截断，屏幕中心 (130,130)。
        cx = 130-int(2-(x-lon)*sx)
        cy = 130-int(2-(lat-y)*sy)
        x0,y0 = (cx-109)//64,(cy-58)//64
        black = np.zeros((64,64),bool)
        area = np.block([[tiles.get((y0+j)*10000+x0+i,black) for i in range(5)]
                         for j in range(3)])
        mask = area[cy-64*y0+Y,cx-64*x0+X] & KEEP
        if not mask.any():
            raise ValueError('参考画面缺少路线')
        masks.append(mask)
    return np.array(masks)


def identify(bgra, masks):
    pixels = np.frombuffer(bgra,dtype=np.uint8).reshape(260,260,4)
    red = np.all(pixels[128:133,128:133,:3]==(0,0,255))
    actual = np.all(pixels[130+Y,130+X,:3]==(255,255,0),axis=2) & KEEP
    if not actual.any():
        return dict(marker=bool(red),index=None,score=0.,margin=0.)
    # 计算所有输入点的路线像素 Dice 系数。相似度过低或有歧义时不补点。
    scores = 2*masks[:,actual].sum(axis=1)/(actual.sum()+masks.sum(axis=(1,2)))
    i,j = np.argsort(scores)[-2:]
    top = float(scores[j])
    margin = top-float(scores[i])
    match = int(j) if top>=.8 and margin>=.1 else None
    # 失锁时可核对停留的底图，不能计为收到定位。
    return dict(marker=bool(red),index=match if red else None,background=match,
                score=round(top,4),margin=round(margin,4))


# 固定 Xvfb、模拟器 9.3.0、100% 缩放。每行二值化成一个字节，严格查表。
MEM = ('3c26624343434362263c','3838080808080808083e','7c660202060c1830607e',
       '7c0602061c060202467c','0c0c142424447f060404','7e60607c06020202467c',
       '1e30607c66636363261c','7e0606040c0c08181010','3c6662623c664343663c',
       '3c664242673f02020e3c')
CLOCK = ('3c664242424242663c','78080808080808083e','3c460606040830607e',
         '3c4602061c0602463c','0c1c142464447f0404','7e60607c060202463c',
         '1c22607c666262263c','7e0604040c08181010','3c6642663c6642623c',
         '3c664242663e024638')


def digits(raw, *, clock=False):
    if clock:
        pixels = np.frombuffer(raw,np.uint8).reshape(24,168,4)[7:16,:,2]
        columns,table = [4,12,24,32,44,52,72,80,92,100,112,120], CLOCK
    else:
        pixels = np.frombuffer(raw,np.uint8).reshape(21,134,4)[6:16,:,2]
        columns,table = [14,22,30,42,54,62,70,82], MEM
    result = []
    for start in columns:
        key = np.packbits(pixels[:,start:start+8]<160).tobytes().hex()
        if key not in table:
            raise ValueError(f'未知字形 {start} {key}')
        result.append(table.index(key))
    if clock:
        h,m,s = [10*result[i]+result[i+1] for i in (0,2,4)]
        value = h*3600+m*60+s
        if s>=60 or m>=60 or value>=COUNT or result[6:]!=[0,0,0,2,2,3]:
            raise ValueError('播放器时长异常')
        return value
    if result[4:]!=[2,5,2,4]:
        raise ValueError('内存上限不是固定的 252.4 kB')
    value = 100*result[0]+10*result[1]+result[2]+result[3]/10
    if value>252.4:
        raise ValueError('内存读数越界')
    return value


def stats(values):
    values = sorted(values)
    if not values:
        return None
    return dict(count=len(values),min_ms=values[0],p95_ms=values[(95*len(values)-1)//100],
                max_ms=values[-1])


def read_samples(path, masks=None):
    cache = {}
    frames = []
    with ZipFile(path) as z:
        for item in json.loads(z.read('samples.json')):
            begin, end = item['begin'],item['end']
            if end<begin or (frames and frames[-1]['end']>begin):
                raise ValueError('采样时间重叠或倒序')
            row = dict(begin=begin,end=end)
            for kind in (('memory','screen') if masks is not None else ('label',)):
                key = item[kind]
                if not key.startswith(kind+'/'):
                    raise ValueError('图像与采样通道不符')
                if key not in cache:
                    raw = z.read(key)
                    cache[key] = (identify(raw,masks) if kind=='screen' else
                                  {kind:digits(raw,clock=kind=='label')})
                row.update(cache[key])
            frames.append(row)
    if not frames:
        raise ValueError('没有采样数据')
    return frames


def first_seen(rows, key):
    result = {}
    previous = -1
    for row in rows:
        idx = row.get(key)
        if idx is None:
            continue
        if idx<previous:
            raise ValueError(f'{key} 倒序')
        result.setdefault(idx,row['end'])
        previous = idx
    return result


def screen_stats(frames, labels, commands):
    seen = first_seen(frames,'index')
    clock = first_seen(labels,'label')
    # 时钟采样启动较晚，首个刻度不一定采到切换瞬间。
    clock.pop(labels[0]['label'],None)
    matched = sorted(seen.keys() & clock.keys())
    delta = {n:seen[n]-clock[n] for n in matched}
    def intervals(rows):
        return stats(b['end']-a['end'] for a,b in zip(rows,rows[1:]))
    gaps = []
    previous = None
    for r in frames:
        if r['marker']!=previous:
            gaps.append([r['end'],r['marker']])
            previous = r['marker']
    backgrounds = sorted({r['background'] for r in frames
                          if not r['marker'] and r.get('background') is not None})
    peak = max(frames,key=lambda r:r['memory'])
    first = [v for v in frames if v.get('index') is not None]
    missing = [i for i in range(COUNT) if i not in seen]
    return dict(screen_samples=len(frames),screen_intervals=intervals(frames),
                label_samples=len(labels),label_intervals=intervals(labels),
                sampling_from_ms=frames[0]['begin'],sampling_to_ms=frames[-1]['end'],
                label_from_ms=labels[0]['begin'],label_to_ms=labels[-1]['end'],
                memory_max_display=peak['memory'],peak_ms=peak['end'],
                memory_min_display=min(r['memory'] for r in frames),
                marker_changes=gaps,backgrounds_without_marker=backgrounds,
                matched_screens=len(seen),missing_indices=missing,
                seen_in_pause=len([t for t in seen.values() if commands['pause']<=t<commands['resume']]),
                unidentified_samples=sum(r['marker'] and r['index'] is None for r in frames),
                min_score=min((r['score'] for r in first),default=None),
                min_margin=min((r['margin'] for r in first),default=None),
                screen_minus_label=stats(delta.values()),
                before_label=sum(v<0 for v in delta.values()),
                observations=[[i,seen.get(i),clock.get(i),delta.get(i)] for i in range(COUNT)])


MASK_SHA = '5d5753915c527a588d2eb749375e3b730831881a498defed126c5b786a326b47'
SCHEDULE = dict(start=0,play=250,pause=25000,resume=36000,hold=66000,release=76000,
                lap=104000,stop=163000,save=163500)


def validate_masks(masks):
    if (masks.shape!=(COUNT,*KEEP.shape) or masks.dtype!=np.bool_ or
            sha256(masks.tobytes()).hexdigest()!=MASK_SHA):
        raise ValueError('参考路线图像不符')


def match_positions(points, route):
    """暂停了 GPX 播放，不能直接用 FIT 时间戳索引。只统计一米内的唯一位置。"""
    from tools.activity_fit import distance_m
    hits = []
    unknown = 0
    for pt in points:
        candidates = [i for i,p in enumerate(route) if distance_m(pt,p)<=1]
        if len(candidates)==1:
            hits.append(candidates[0])
        else:
            unknown += 1
    return dict(unique=len(set(hits)),unknown=unknown,repeated=len(hits)-len(set(hits)),
                reversed=sum(a>b for a,b in zip(hits,hits[1:])),
                missing_indices=sorted(set(range(len(route)))-set(hits)))


def recording(path, commands, route):
    from tools.activity_fit import inspect,read_activity,timed_records
    from tools.fit_crosscheck import check
    from tools.outdoor import compare_actions
    report = inspect(path)
    cross = check(path)
    _,messages,_,windows = read_activity(path)
    active = timed_records((m for m in messages if m.name=='record'),windows)
    points = [(r.position_lat,r.position_long) for r in active
              if r.position_lat is not None and r.position_long is not None]
    positions = match_positions(points,route)
    observed = [dict(kind='manual' if k=='lap' else k,at_s=round((commands[k]-commands['start'])/1000,3))
                for k in ('pause','resume','lap','stop')]
    actions = [a for a in report['timeline']['actions'] if a['kind']!='distance']
    pairing = compare_actions(observed,actions)
    fields = ('crc','elapsed_s','timer_s','pauses','manual_laps','distance_laps','records',
              'hr_samples','timer_gps','max_gap_s','over_5s','distance_m','finish')
    return dict(**{k:report[k] for k in fields},positions=positions,operations=pairing,
                decoders_agree=cross['timing_agrees'],timeline_issues=cross['issues'])


def load_commands(path):
    actions = json.loads(path.read_text())
    times = [actions[k] for k in SCHEDULE]
    if (any(type(t)!=int or abs(t-SCHEDULE[k])>1000 for t,k in zip(times,SCHEDULE))
            or any(a>=b for a,b in zip(times,times[1:]))):
        raise ValueError('操作时间与压力试验计划不符')
    return actions


def review(folder):
    from tools.edge_trial import profile_stats
    gpx = folder/'stress.gpx'
    if digest(gpx)!=INPUT:
        raise ValueError('压力回放输入不符')
    route = reference_points(gpx)
    with np.load(folder/'expected.npz') as archive:
        masks = archive['masks']
    validate_masks(masks)
    programs = json.loads((folder/'programs.json').read_text())
    if (set(programs)!={'ordinary','diagnostic','repeat','timer'}
            or any(not re.fullmatch('[0-9a-f]{64}',v) for v in programs.values())
            or len(set(programs.values()))!=3 or programs['ordinary']!=programs['repeat']):
        raise ValueError('程序对照关系有误')
    files = ['stress.gpx','expected.npz','control.log','programs.json']
    runs = {}
    issues = []
    for name,tag in [('ordinary','map'),('diagnostic','control'),
                     ('repeat','repeat-map'),('timer','timer')]:
        commands = load_commands(folder/(tag+'.json'))
        fit = 'stress-'+tag+'.fit'
        files.extend([tag+'.json',fit])
        rec = recording(folder/fit,commands,route)
        run = dict(commands_ms=commands,fit=rec)
        runs[name] = run
        if rec['operations']['missing'] or rec['operations']['extra'] or rec['timeline_issues']:
            issues.append(name+' 原厂事件与操作不一致')
        if rec['positions']['unique']<COUNT or any(rec['positions'][key]
                for key in ('unknown','reversed','repeated')):
            issues.append(name+' FIT 定位与完整输入未逐点对应')
        if rec['over_5s']:
            issues.append(name+' 存在超过 5 秒的定位间隔，含主动中断')
        if (rec['finish']['record_to_session_m'] or 0)>1:
            issues.append(name+' 活动摘要终点与末次定位相差超过 1 米')
        if name in ('repeat','timer'):
            continue
        files.extend([tag+'.zip',tag+'-label.zip'])
        frames = read_samples(folder/(tag+'.zip'),masks)
        labels = read_samples(folder/(tag+'-label.zip'))
        screen = screen_stats(frames,labels,commands)
        run['screen'] = screen
        if screen['missing_indices'] or screen['unidentified_samples']:
            issues.append(name+' 画面识别不完整')
        if any(row[2] is None for row in screen['observations']):
            issues.append(name+' 播放器刻度覆盖不完整')
        if screen['memory_max_display']>=205:
            issues.append(name+' 内存读数达到或超过 205')
        times = screen['screen_minus_label']
        if not times or times['p95_ms']>2000 or screen['before_label']:
            issues.append(name+' 画面与播放器时间差异常')
        changes = screen['marker_changes']
        if ([flag for _,flag in changes]!=[False,True,False,True,False]
                or not commands['play']<=changes[1][0]<commands['hold']<=changes[2][0]
                <commands['release']<=changes[3][0]<changes[4][0]<=commands['stop']):
            issues.append(name+' 定位标记消失与恢复时间不符')
    log = (folder/'control.log').read_text()
    profile = profile_stats(log,COUNT)
    if not profile['within_memory']:
        issues.append('诊断内存超限')
    return dict(sha256={f:digest(folder/f) for f in files},runs=runs,profile=profile,
                diagnostic_holds=sum(r.startswith('HOLD35,') for r in log.splitlines()),
                issues=issues)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--prepare',action='store_true',help='从已生成的香港地图导出试验输入到新目录')
    args = parser.parse_args()
    if args.prepare:
        args.folder.mkdir(parents=True)
        path = args.folder/'stress.gpx'
        generate(Path('build/hk/route.gpx'),path)
        masks = reference(Path('build'),path)
        validate_masks(masks)
        np.savez_compressed(args.folder/'expected.npz',masks=masks)
        return
    result = review(args.folder)
    print(json.dumps(result,indent=2,ensure_ascii=False))
    if result['issues']:
        parser.exit(1,'存在待复核项，详见 issues。\n')


if __name__=='__main__':
    main()
