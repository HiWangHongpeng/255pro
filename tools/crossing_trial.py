"""沿香港原 GPX 逐段抽点，核查普通字段跨地图分块时的实际像素。"""
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image

from bundle import digest
from tools.ahead_trial import reference, read_schedule, screenshot

LEAD = 3
TAIL = 6


def semicircles(route):
    """按本次模拟器的坐标表示重建经纬度，单位与 FIT 一致。"""
    return np.trunc(np.asarray(route)*2**31/180)*180/2**31


def positions(build, source):
    route, _, distance = reference(source)
    text = (build/'generated/Offline.mc').read_text()
    lon, lat, sx, sy = [float(re.search(r'const '+key+r'=([-\d.]+)d;', text)[1])
                        for key in ('LON','LAT','SX','SY')]
    xy = 128 + (route-[lon,lat])*[sx,-sy]
    cells = np.floor(xy/64).astype(int)
    indices = runs(cells)
    if len(indices)!=237 or len(set(map(tuple,cells)))!=214:
        raise ValueError('需要香港 4 米/像素的普通版地图')
    # 分段使用原始点。投影渲染前先取整为模拟器定位坐标，避免整数边界差 1 像素。
    fixed = 128 + (semicircles(route)-[lon,lat])*[sx,-sy]
    return [dict(point=int(i), meters=round(float(distance[i]),1), cell=cells[i].tolist(),
                 source_center=(130-np.trunc(130-xy[i]).astype(int)).tolist(),
                 center=(130-np.trunc(130-fixed[i]).astype(int)).tolist()) for i in indices]


def runs(cells):
    """A→B→A 保留三段。首尾取原点，其余取段内中间的一个原始点。"""
    edges = np.r_[0,np.flatnonzero(np.any(np.diff(cells,axis=0),axis=1))+1,len(cells)]
    mid = (edges[:-1]+edges[1:]-1)//2
    mid[0], mid[-1] = 0,len(cells)-1
    return mid


def trajectory(source, rows):
    original = ET.parse(source).findall('.//{*}trkpt')
    root = ET.Element('gpx',version='1.1',creator='FR255 Pro crossing',
                      xmlns='http://www.topografix.com/GPX/1/1')
    segment = ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
    for i,row in enumerate([rows[0]]*LEAD+rows+[rows[-1]]*TAIL):
        p = original[row['point']]
        pt = ET.SubElement(segment,'trkpt',lat=p.get('lat'),lon=p.get('lon'))
        ET.SubElement(pt,'ele').text = p.findtext('{*}ele')
        ET.SubElement(pt,'time').text = (datetime(2025,1,1)+timedelta(seconds=i)).isoformat()+'Z'
    return ET.tostring(root, encoding='utf-8',xml_declaration=True)


def prepare(build, source, folder):
    rows = positions(build,source)
    (folder/'cross.gpx').write_bytes(trajectory(source,rows))
    return len(rows)+LEAD+TAIL


# 裁掉上下方导航文字和剖面。四种地图要素按原色分别匹配。
COLORS = [(0,255,255),(170,85,0),(0,255,0),(255,255,255)]
NAMES = ['route','contour','trail','road']
Y,X = np.mgrid[-52:30,-108:109]
KEEP = X*X+Y*Y>7**2


def layers(rgb):
    out = np.zeros(rgb.shape[:2],dtype=np.uint8)
    for i,color in enumerate(COLORS,1):
        out[np.all(rgb==color,axis=2)] = i
    return out


def templates(build, rows):
    text = (build/'generated/Offline.mc').read_text()
    pairs = re.findall(r'key==(-?\d+)\) \{ return vector .*?Rez.Drawables.b(\d+);',text)
    tiles = {}
    for key,n in pairs:
        image = np.asarray(Image.open(build/f'tiles/b{n}.png').convert('RGB'))
        if image.shape!=(64,64,3):
            raise ValueError('分块尺寸不符')
        tiles[int(key)] = layers(image)
    if len(pairs)!=612 or len(tiles)!=612:
        raise ValueError('地图索引不完整')
    black = np.zeros((64,64),dtype=np.uint8)
    masks = []
    for row in rows:
        cx,cy = row['center']
        x0,y0 = (cx+X.min())//64,(cy+Y.min())//64
        area = np.block([[tiles.get((y0+j)*10000+x0+i,black) for i in range(5)]
                         for j in range(3)])
        mask = area[cy-64*y0+Y,cx-64*x0+X]*KEEP
        if not (mask==1).any():
            raise ValueError('参考画面缺少路线')
        masks.append(mask)
    return np.array(masks)


def identify(actual, masks, sizes):
    """对整条路线逐点比对颜色和位置。匹配与时间轴无关，保留未识别和近似并列。"""
    ink = actual!=0
    overlap = (masks[:,ink]==actual[ink]).sum(axis=1)
    scores = 2*overlap/(sizes+ink.sum()).clip(min=1)
    j,i = np.argsort(scores)[-2:]
    score,margin = float(scores[i]),float(scores[i]-scores[j])
    found = int(i) if score>=.8 and margin>=.1 else None
    return found, round(score,4), round(margin,4)


def seams(center, ref, actual):
    """按同色相邻像素对计数，包含斜向。只比较分界线两侧的已绘制像素。"""
    cx,cy = center
    stats = np.zeros((4,3),dtype=int)
    for coord,a,b in ((X+cx,ref,actual),((Y+cy).T,ref.T,actual.T)):
        left = np.flatnonzero(coord[0,:-1]%64==63)
        for delta in (-1,0,1):
            start = max(0,-delta)
            stop = len(a)-max(0,delta)
            l,r = slice(start,stop),slice(start+delta,stop+delta)
            color = a[l,left]
            pair = (color!=0)&(color==a[r,left+1])
            sides = (color==b[l,left]).astype(int)+(color==b[r,left+1])
            # 列 0/1/2 分别表示两侧都被遮挡或缺失、仅见一侧、两侧均可见。
            np.add.at(stats,(color[pair]-1,sides[pair]),1)
    return stats.tolist()


def scan(folder, stamps, masks, rows, *, tag='map'):
    sizes = (masks!=0).sum(axis=(1,2))
    seen = {}
    for n,stamp in enumerate(stamps):
        rgb = np.asarray(screenshot(folder,tag,n))
        red = bool(np.all(rgb[128:133,128:133]==[255,0,0]))
        roi = rgb[130+Y,130+X]
        key = roi.tobytes()
        if key not in seen:
            actual = layers(roi)*KEEP
            i,score,margin = identify(actual,masks,sizes)
            counts = {}
            if i is not None:
                for k,name in enumerate(NAMES,1):
                    ref = masks[i]==k
                    counts[name] = [int((ref & (actual==k)).sum()),int(ref.sum()),int((actual==k).sum())]
            edge = None if i is None else seams(rows[i]['center'],masks[i],actual)
            seen[key] = dict(index=i,score=score,margin=margin,colors=counts,edges=edge)
        yield dict(frame=n,ms=stamp,red=red,**seen[key])


def summarize(rows, frames, fit_ids):
    """一段只取首个有红点且可唯一辨认的画面，不能用前后两帧补缺。"""
    seen = {}
    order = []
    for f in frames:
        i = f['index']
        if not f['red'] or i is None:
            continue
        if not order or order[-1]!=i:
            order.append(i)
        seen.setdefault(i,f)
    missing = [i for i in range(len(rows)) if i not in seen]
    backwards = [[a,b] for a,b in zip(order,order[1:]) if b<a]
    steps = sum(b==a+1 for a,b in set(zip(order,order[1:])))
    colors = {}
    for k,name in enumerate(NAMES):
        edges = [sum(f['edges'][k][j] for f in seen.values()) for j in range(3)]
        samples = [(i,*f['colors'][name]) for i,f in seen.items()]
        valid = [(i,n,r,d) for i,n,r,d in samples if r>=20]
        colors[name] = dict(edges=edges,comparable=len(valid),
                            missing=[i for i,n,r,d in valid if not n],
                            weak=[i for i,n,r,d in valid if 2*n<r],
                            matched=sum(n for i,n,r,d in samples),
                            reference=sum(r for i,n,r,d in samples),
                            actual=sum(d for i,n,r,d in samples))
    points = []
    for i,row in enumerate(rows):
        f = seen.get(i)
        points.append(dict(**row,fit=i in fit_ids,
                           first_ms=f['ms'] if f else None,
                           frame=f['frame'] if f else None,
                           score=f['score'] if f else None))
    edge_count = [sum(group[j] for f in seen.values() for group in f['edges']) for j in range(3)]
    return dict(points=points,edges=edge_count,screen=len(seen),fit=len(fit_ids),
                only_screen=sorted(seen.keys()-fit_ids),only_fit=sorted(fit_ids-seen.keys()),
                neither=[i for i in missing if i not in fit_ids],missing=missing,
                cells=len({tuple(rows[i]['cell']) for i in seen}),steps=steps,
                backwards=backwards,colors=colors,
                min_score=min((f['score'] for f in seen.values()),default=None),
                with_red=sum(f['red'] for f in frames),
                unrecognized=sum(f['red'] and f['index'] is None for f in frames))


def match_fixes(route, fixes):
    """按位置和 1 米容差核对 FIT。起末端重复采样已折叠，不按模拟时间猜测。"""
    from tools.activity_fit import distance_m
    hits = set()
    unresolved = 0
    for point in fixes:
        ids = [i for i,p in enumerate(route) if distance_m(point,p)<=1]
        if len(ids)==1:
            hits.add(ids[0])
        else:
            unresolved += 1
    return hits,unresolved


def activity(folder):
    from tools.activity_fit import inspect, read_activity, reference_points, timed_records
    from tools.fit_crosscheck import check
    path = folder/'map.fit'
    decoded = check(path)
    fit = inspect(path)
    _,messages,_,windows = read_activity(path,compact=True)
    records = (m for m in messages if m.name=='record')
    fixes = [(m.position_lat,m.position_long) for m in timed_records(records,windows)
             if m.position_lat is not None and m.position_long is not None]
    route = reference_points(folder/'cross.gpx')[LEAD:-TAIL]
    ids,unresolved = match_fixes(route,fixes)
    exact = set(map(tuple,semicircles(route))) & set(fixes)
    return ids,dict(decoded=decoded,fixes=len(fixes),unresolved=unresolved,
                    semicircle_matches=len(exact),position_gaps=fit['position_gaps'],
                    **{k:fit[k] for k in ('crc','distance_m','timer_gps','max_gap_s','over_5s','lap_check')})


def export_reference(build, source, folder):
    import zlib
    rows = positions(build,source)
    masks = templates(build,rows)
    (folder/'positions.json').write_text(json.dumps(rows)+'\n')
    (folder/'layers.z').write_bytes(zlib.compress(masks.tobytes()))
    if trajectory(source,rows)!=(folder/'cross.gpx').read_bytes():
        raise ValueError('回放 GPX 与原路线不一致')


def load_reference(folder):
    from hashlib import sha256
    import zlib
    if (digest(folder/'positions.json')!='4871b18b36038f9571ca4aa07cca96e7ce2ea3776d1c4bd156890ee355e88e16'
            or digest(folder/'cross.gpx')!='cdd6910db962327952c2dcf594cd0ca2e2bf7feec550415efc569de2d35f4e54'):
        raise ValueError('香港跨块位置表或输入 GPX 已改变')
    rows = json.loads((folder/'positions.json').read_text())
    raw = zlib.decompress((folder/'layers.z').read_bytes())
    if sha256(raw).hexdigest()!='f60a93910560fe3d0832cdd6b99731bb64470fe49bbd67faaa758357196723a0':
        raise ValueError('地图参考像素已改变，需核对道路、高程与编译资源')
    return rows,np.frombuffer(raw,dtype=np.uint8).reshape(len(rows),*KEEP.shape)


def review(folder,output):
    from tools.field_memory import measure
    rows,masks = load_reference(folder)
    files = (folder/'map.sha256').read_text().splitlines()
    if (len(files)!=2 or not re.fullmatch(r'[0-9a-f]{64}  /tmp/f\.prg',files[0])
            or files[1]!=digest(folder/'cross.gpx')+'  /tmp/a.gpx'):
        raise ValueError('容器内的程序或输入记录不符')
    if (folder/'map.prg').exists() and digest(folder/'map.prg')!=files[0][:64]:
        raise ValueError('字段程序与容器记录不符')
    seconds = len(rows)+LEAD+TAIL
    plan = dict(start=-400,play=0,stop=seconds*1000,save=seconds*1000+400)
    _,actions,stamps = read_schedule(folder/'map.ui','field',plan=plan,seconds=seconds)
    memory = measure(folder,('map',),seconds,output)['map']
    frames = list(scan(folder,stamps,masks,rows))
    ids,fit = activity(folder)
    analysis = summarize(rows,frames,ids)
    issues = []
    if analysis['missing']:
        issues.append(f"画面未确认 {len(analysis['missing'])} 段")
    if analysis['backwards']:
        issues.append('屏幕位置出现倒序')
    if analysis['unrecognized']:
        issues.append('存在无法辨认的红点帧')
    if any(not f['red'] for f in frames if LEAD*1000<=f['ms']<(seconds-TAIL)*1000):
        issues.append('移动时段有画面缺少定位红点')
    if len(ids)!=len(rows):
        issues.append(f"FIT 未确认 {len(rows)-len(ids)} 段")
    if fit['unresolved']:
        issues.append('有 FIT 坐标无法唯一匹配')
    if fit['over_5s']:
        issues.append('FIT 有超过 5 秒的定位间隔')
    decoded = fit['decoded']
    if fit['semicircle_matches']!=len(rows):
        issues.append('部分投影坐标缺少 FIT 精确对照')
    if (decoded['issues'] or decoded['pauses'] or decoded['timer_events']!=2
            or decoded['laps']!=1+len(decoded['actions']['distance'])
            or not all(fit['lap_check'][k] for k in ('count_ok','ordered','timer_s_ok','distance_m_ok'))):
        issues.append('FIT 事件待核对')
    if any(not decoded[k]['positive'] for k in ('heart_rate','cadence')):
        issues.append('缺少有效心率或步频')
    if any(c['weak'] for c in analysis['colors'].values()):
        issues.append('部分位置的地图要素重合不足一半')
    if memory['unknown']:
        issues.append('状态栏内存有未核对的图案')
    if output:
        (output/'frames.json').write_text(json.dumps(frames,separators=(',',':'))+'\n')
    return dict(program=files[0][:64],gpx=digest(folder/'cross.gpx'),actions_ms=actions,
                frames=len(frames),max_sample_gap_ms=max(np.diff(stamps).tolist()),
                analysis=analysis,memory=memory,fit=fit,issues=issues)


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--source',type=Path,default=Path('build/hk/route.gpx'))
    parser.add_argument('--export',type=Path,help='从原始构建目录导出底图参考')
    parser.add_argument('--screens',type=Path)
    parser.add_argument('--html',type=Path)
    args = parser.parse_args()
    if args.export:
        export_reference(args.export,args.source,args.folder)
    data = review(args.folder,args.screens)
    if args.html:
        if args.html.suffix.lower()!='.html':
            parser.error('请指定 .html 页面')
        from tools.crossing_report import render
        args.html.write_text(render(data,args.folder),encoding='utf-8')
    print(json.dumps(data,ensure_ascii=False,indent=2))
    if data['issues']:
        parser.exit(1,'存在待复核项，详见报告。\n')
