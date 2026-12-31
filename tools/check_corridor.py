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
    return check_route(build,route,250,minimum,build/sample/'map.npz',build/sample/'highways.osm')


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


def verify_resources(build,rows):
    """从待编译 XML 重建位图，逐块核对资源映射和实际 PNG。"""
    from maps import raster, unpack

    folder = build/'tiles'
    vectors = {name:int(key) for key,name,_ in rows}
    bitmaps = {name:int(key) for key,_,name in rows}
    if not rows or any(len(group)!=len(rows) for group in (vectors,bitmaps,set(vectors.values()))):
        raise ValueError('分块编号、位置或资源映射重复或缺失')
    definitions = ET.parse(folder/'bitmaps.xml').getroot()
    if len(definitions)!=len(rows) or {m.get('id') for m in definitions}!=set(bitmaps):
        raise ValueError('位图资源列表与分块索引不一致')
    for item in definitions:
        if item.tag!='bitmap' or item.get('filename')!=item.get('id')+'.png':
            raise ValueError('位图文件名与资源编号不符')
    tiles = {}
    for item in ET.parse(folder/'tiles.xml').getroot():
        name = item.get('id')
        if item.tag!='jsonData' or name not in vectors:
            raise ValueError('矢量资源未在分块索引声明')
        key = vectors[name]
        y = (key+5000)//10000
        xy = (key-y*10000,y)
        if xy in tiles:
            raise ValueError('矢量分块重复')
        words = json.loads(item.text or 'null')
        if not isinstance(words,list) or len(words)>400:
            raise ValueError('矢量分块格式或线段数量无效')
        for word in words:
            if type(word) is not int or not 0<=word<1<<30 or max(unpack(word)[1])>64:
                raise ValueError('矢量线段编码越界')
        tiles[xy] = words
    if len(tiles)!=len(rows):
        raise ValueError('矢量分块缺失')
    for name,key in bitmaps.items():
        y = (key+5000)//10000
        expected = raster(tiles,key-y*10000,y)
        with Image.open(folder/(name+'.png')) as actual:
            if actual.mode!='RGB' or actual.size!=(64,64) or actual.tobytes()!=expected.tobytes():
                raise ValueError(f'预绘分块 {name} 与矢量重绘结果不一致')
    return tiles


def check_label_windows(labels,bitmap_index,folder):
    """用最终写入的 PNG 和标注表逐像素复查字框，包含左、上及左上相邻块。"""
    from functools import lru_cache

    files = {value:folder/(name+'.png') for name,value in bitmap_index.items()}
    @lru_cache(maxsize=64)
    def read(key):
        if key not in files:
            raise ValueError('高程标注的字框越过地图边界')
        with Image.open(files[key]) as bitmap:
            return bitmap.copy()

    occupied = set()
    for key,code in labels.items():
        u,v = code&63,(code>>6)&63
        if u>40 or v>50 or code>>12>9500:
            raise ValueError('高程标注越界')
        for y in range(v-12,v+13):
            j,b = divmod(y,64)
            for x in range(u-22,u+23):
                i,a = divmod(x,64)
                pos = (key+10000*j+i,a,b)
                if pos in occupied:
                    raise ValueError('高程标注相互遮挡')
                occupied.add(pos)
                if read(pos[0]).getpixel((a,b)) in ((0,255,255),(0,255,0),(255,255,255)):
                    raise ValueError('高程标注遮挡路线或道路')


def check_route(build,route,corridor,minimum=0,dem=None,osm=None,*,route_labels=False):
    # 像素宽度固定为 4 米。验证独立于生成器的检查点及图块索引。
    pad = corridor/4 + min(.5,corridor*.01/4)
    source = (build/'generated/Offline.mc').read_text()
    coords = {name: float(value) for name, value in re.findall(r'const (\w+)=([^;]+)d;',source)}
    rows = re.findall(r'key==(-?\d+)\) \{ return vector \? Rez\.JsonData\.(tile\d+) : Rez\.Drawables\.(b\d+);',source)
    tiles = verify_resources(build,rows)
    bitmap_index = {name:int(key) for key,_,name in rows}
    encoded = re.findall(r'key==(-?\d+)\) \{ return (\d+);',source.split('const LABEL_COUNT=')[-1])
    labels = {int(key):int(code) for key,code in encoded}
    count = re.search(r'const LABEL_COUNT=(\d+);',source)
    if not count or int(count[1])!=len(labels) or len(encoded)!=len(labels) or labels.keys()-set(bitmap_index.values()):
        raise ValueError('高程标注索引不一致')
    if route_labels:
        check_label_windows(labels,bitmap_index,build/'tiles')
    pixels = set()
    for name,key in bitmap_index.items():
        row = (key+5000)//10000
        col = key-row*10000
        with Image.open(build/f'tiles/{name}.png') as bitmap:
            if key in labels and not route_labels:
                code = labels[key]
                x,y = code&63,(code>>6)&63
                if not (23<=x<=40 and 13<=y<=50 and code>>12<=9500):
                    raise ValueError('高程标注越界')
                box = bitmap.crop((x-22,y-12,x+23,y+13))
                if any(rgb in ((0,255,255),(0,255,0),(255,255,255)) for _,rgb in box.getcolors()):
                    raise ValueError('高程标注遮挡路线或道路')
            pixels.update((col*64+i%64, row*64+i//64) for i,rgb in enumerate(bitmap.get_flattened_data() if hasattr(bitmap,"get_flattened_data") else bitmap.getdata())
                          if rgb == (0,255,255))
    if not pixels:
        raise ValueError('矢量和预绘资源索引不一致或缺少路线')
    graph = defaultdict(set)
    layers = Counter()
    for (x,y),words in tiles.items():
        key = y*10000+x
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
            or (minimum and set(layers)!={0,1,2,3}) or distance < minimum):
        raise ValueError('路线连通性、距离或图层不合格')
    delta = label_stats(coords,labels,dem) if dem else None
    if route_labels and delta and delta['max_m']>6:
        raise ValueError('沿线标注高程与制图输入不符')
    extra = {}
    if osm is not None:
        from tools.check_junctions import verify as verify_junctions
        params = tuple(coords[key] for key in ('LON','LAT','SX','SY'))
        extra['junctions'] = verify_junctions(osm,params,tiles)
    if not minimum:
        return dict(verified_tiles=len(tiles),verified_segments=sum(layers.values()),
                    probes=checks,route_vertices=len(graph),route_pixels=len(pixels),label_dem_delta=delta,**extra)
    if extra:
        print('岔路核查',extra['junctions'])
    print('标注锚点与制图 DEM 的高差',delta)
    print(f'{distance:.1f} m，{checks} 个走廊断面，{len(graph)} 个连通顶点，{len(pixels)} 个连通像素，{len(tiles)} 块，{len(labels)} 处高程标注，分层线段 {layers}')


if __name__ == '__main__':
    import sys
    if not __package__:
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    verify(Path('build'),sys.argv[1] if len(sys.argv)>1 else 'long')
