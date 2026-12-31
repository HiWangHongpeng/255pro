"""验证生成后的分块覆盖、四图层与路线端点连通性。"""
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from PIL import Image


def verify(build, sample='long'):
    minimum = {'long':10000, 'hk':50000}[sample]
    gpx = ET.parse(build/sample/'route.gpx')
    route = [(float(p.get('lon')),float(p.get('lat'))) for p in gpx.findall('.//{*}trkpt')]
    return check_route(build,route,250,minimum,build/sample/'map.npz')


def label_stats(coords,labels,dem):
    """逆投影已编码的标注，与制图 DEM 在锚点的插值对照。"""
    if not labels:
        return None
    import numpy as np
    from climbs import heights
    points = []
    for key,code in labels.items():
        row = (key+5000)//10000
        col = key-row*10000
        lon = coords['LON']+(64*col+(code&63)-128)/coords['SX']
        lat = coords['LAT']-(64*row+((code>>6)&63)-128)/coords['SY']
        points.append((lon,lat,(code>>12)-500))
    lon,lat,z = np.array(points).T
    errors = np.abs(heights(dem,lon,lat)-z)
    if not np.isfinite(errors).all():
        raise ValueError('高程标注处 DEM 无效')
    return dict(p95_m=round(float(np.quantile(errors,.95,method='inverted_cdf')),2),
                max_m=round(float(errors.max()),2))


def check_route(build,route,corridor,minimum=0,dem=None):
    # 像素宽度固定为 4 米。验证独立于生成器的检查点及图块索引。
    pad = corridor/4 + min(.5,corridor*.01/4)
    source = (build/'generated/Offline.mc').read_text()
    coords = {name: float(value) for name, value in re.findall(r'const (\w+)=([^;]+)d;',source)}
    rows = re.findall(r'key==(-?\d+)\) \{ return vector \? Rez\.JsonData\.(tile\d+) : Rez\.Drawables\.(b\d+);',source)
    index = {name:int(key) for key,name,_ in rows}
    bitmap_index = {name:int(key) for key,_,name in rows}
    encoded = re.findall(r'key==(-?\d+)\) \{ return (\d+);',source.split('const LABEL_COUNT=')[-1])
    labels = {int(key):int(code) for key,code in encoded}
    count = re.search(r'const LABEL_COUNT=(\d+);',source)
    if not count or int(count[1])!=len(labels) or len(encoded)!=len(labels) or labels.keys()-set(index.values()):
        raise ValueError('高程标注索引不一致')
    pixels = set()
    for name,key in bitmap_index.items():
        row = (key+5000)//10000
        col = key-row*10000
        with Image.open(build/f'tiles/{name}.png') as bitmap:
            if key in labels:
                code = labels[key]
                x,y = code&63,(code>>6)&63
                if not (23<=x<=40 and 13<=y<=50 and code>>12<=9500):
                    raise ValueError('高程标注越界')
                box = bitmap.crop((x-22,y-12,x+23,y+13))
                if any(rgb in ((0,255,255),(0,255,0),(255,255,255)) for _,rgb in box.getcolors()):
                    raise ValueError('高程标注遮挡路线或道路')
            pixels.update((col*64+i%64, row*64+i//64) for i,rgb in enumerate(bitmap.get_flattened_data() if hasattr(bitmap,"get_flattened_data") else bitmap.getdata())
                          if rgb == (0,255,255))
    if set(index.values()) != set(bitmap_index.values()) or not pixels:
        raise ValueError('矢量和预绘资源索引不一致或缺少路线')
    tiles = set()
    graph = defaultdict(set)
    layers = Counter()
    for elem in ET.parse(build/'tiles/tiles.xml').getroot():
        key = index[elem.get('id')]
        y = (key+5000)//10000
        x = key-y*10000
        tiles.add((x,y))
        words = json.loads(elem.text)
        if key in labels:
            code = labels[key]
            anchors = {(round((((v>>21)&127)+((v>>7)&127))/2),
                        round((((v>>14)&127)+(v&127))/2)) for v in words if v>>28==0}
            if (code&63,(code>>6)&63) not in anchors:
                raise ValueError('标注偏离等高线')
        for v in words:
            kind = v>>28
            layers[kind] += 1
            if kind==3:
                a = (64*x+((v>>21)&127),64*y+((v>>14)&127))
                b = (64*x+((v>>7)&127),64*y+(v&127))
                graph[a].add(b)
                graph[b].add(a)

    projected = [(128+(lon-coords['LON'])*coords['SX'],128+(coords['LAT']-lat)*coords['SY'])
                 for lon,lat in route]
    start = tuple(map(round,projected[0]))
    visited = set()
    pending = [start]
    while pending:
        x,y = pending.pop()
        if (x,y) in visited or (x,y) not in pixels:
            continue
        visited.add((x,y))
        pending.extend((x+i,y+j) for i in (-1,0,1) for j in (-1,0,1))
    if visited!=pixels:
        raise ValueError('预绘路线存在不连通像素')
    distance = 0
    checks = 0
    for a,b in zip(projected, projected[1:]):
        length = math.dist(a,b)*4
        distance += length
        # 每 4 m 以内取样，检查含最多 2 m 余量的整个正方形覆盖。
        steps = max(1,math.ceil(length/4))
        for k in range(steps+1):
            x,y = (u+(v-u)*k/steps for u,v in zip(a,b))
            if not any((round(x)+dx,round(y)+dy) in pixels
                       for dx in range(-2,3) for dy in range(-2,3)):
                raise ValueError('GPX 偏离预绘路线超过两个像素')
            for i in range(math.floor((x-pad)/64),math.floor((x+pad)/64)+1):
                for j in range(math.floor((y-pad)/64),math.floor((y+pad)/64)+1):
                    if (i,j) not in tiles:
                        raise ValueError(f'缺少分块 {(i,j)}')
            checks += 1
    seen = set()
    stack = [tuple(map(round,projected[0]))]
    while stack:
        node = stack.pop()
        if node not in seen:
            seen.add(node)
            stack.extend(graph[node]-seen)
    if (not graph or seen!=set(graph) or tuple(map(round,projected[-1])) not in seen
            or (minimum and set(layers)!={0,1,2,3}) or distance < minimum or len(index)!=len(tiles)):
        raise ValueError('路线连通性、距离或图层不合格')
    delta = label_stats(coords,labels,dem) if dem else None
    if not minimum:
        return dict(probes=checks,route_vertices=len(graph),route_pixels=len(pixels),label_dem_delta=delta)
    print('标注锚点与制图 DEM 的高差',delta)
    print(f'{distance:.1f} m，{checks} 个走廊断面，{len(graph)} 个连通顶点，{len(pixels)} 个连通像素，{len(tiles)} 块，{len(labels)} 处高程标注，分层线段 {layers}')


if __name__ == '__main__':
    import sys
    if not __package__:
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    verify(Path('build'),sys.argv[1] if len(sys.argv)>1 else 'long')
