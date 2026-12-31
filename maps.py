"""编译固定范围或轨迹走廊离线地图，图层顺序为等高线、道路、山径、轨迹。"""
import argparse
import math
from pathlib import Path
import xml.etree.ElementTree as ET
from PIL import Image, ImageDraw
from terrain import contour_levels
from navigation import export_navigation
from resource_index import lookup
from climbs import export_climbs


def point(node):
    return float(node.attrib['lon']), float(node.attrib['lat'])


def tracks(path):
    for segment in ET.parse(path).iter():
        if segment.tag.split('}')[-1] in ('trkseg', 'rte'):
            line = [point(p) for p in segment if p.tag.split('}')[-1] in ('trkpt', 'rtept')]
            if len(line) >= 2:
                yield line


def roads(path):
    root = ET.parse(path)
    nodes = {n.get('id'): point(n) for n in root.findall('node')}
    # 共享节点在各条道路中都必须是简化线段的端点。按 OSM 编号拆分，
    # 不因桥下道路与桥面恰好重合而新建连接。同一条路内的自交也保留。
    ways = root.findall("way/tag[@k='highway']/..")
    seen, shared = set(), set()
    for way in ways:
        for ref in way.findall('nd'):
            key = ref.get('ref')
            if key in seen:
                shared.add(key)
            seen.add(key)
    for way in ways:
        tag = way.find("tag[@k='highway']")
        kind = 2 if tag.get('v') in ('path', 'footway', 'steps', 'bridleway') else 1
        line = []
        refs = [ref.get('ref') for ref in way.findall('nd')]
        for i,key in enumerate(refs):
            p = nodes.get(key)
            if p is None:
                yield kind, line
                line = []
            else:
                line.append(p)
                # 保留相邻的第一段，避免两条绕行支路被简化成相同直线。
                if len(line)>1 and i+1<len(refs) and (
                        key in shared or refs[i-1] in shared or refs[i+1] in shared):
                    yield kind, line
                    line = [p]
        yield kind, line


def simplify(line, tolerance=.65):
    # 迭代 Douglas-Peucker，按点到有限线段距离计算
    keep = {0, len(line)-1}
    stack = [(0, len(line)-1)]
    while stack:
        i, j = stack.pop()
        x, y = line[i]
        u, v = line[j][0]-x, line[j][1]-y
        best = tolerance
        split = None
        for k in range(i+1, j):
            a, b = line[k][0]-x, line[k][1]-y
            t = min(1, max(0, (a*u+b*v)/(u*u+v*v or 1)))
            distance = math.hypot(a-t*u, b-t*v)
            if distance > best:
                best, split = distance, k
        if split is not None:
            keep.add(split)
            stack.extend([(i, split), (split, j)])
    return [line[i] for i in sorted(keep)]


def clip(a, b, x, y):
    lo, hi = 0., 1.
    for start, end, origin in zip(a, b, (x, y)):
        if end == start:
            if not origin <= start <= origin+64:
                return
            continue
        l, h = sorted((edge-start)/(end-start) for edge in (origin, origin+64))
        lo, hi = max(lo, l), min(hi, h)
    if lo < hi:
        coords = [round(s+t*(e-s)-o) for t in (lo, hi)
                  for s, e, o in zip(a, b, (x, y))]
        if coords[:2] != coords[2:]:
            return coords


def pack(kind, coords):
    word = kind
    for value in coords:
        word = (word << 7) | value
    return word


def unpack(word):
    return word >> 28, [(word >> shift) & 127 for shift in (21, 14, 7, 0)]


def cells(a, b, pad=0):
    # 包含分块边界两侧，避免平行于接缝的线段丢失。
    x0, y0 = (math.ceil((min(u,v)-pad)/64)-1 for u,v in zip(a,b))
    x1, y1 = (math.floor((max(u,v)+pad)/64) for u,v in zip(a,b))
    for y in range(y0, y1+1):
        for x in range(x0, x1+1):
            yield x,y


class Tiles(dict):
    """保持矢量线段编码不变，单独记录标注锚点。"""
    def __init__(self, *args):
        super().__init__(*args)
        self.labels = {}


def choose_labels(tiles, candidates):
    # 每块最多一处，给文字预留 44×24 像素。用成图检查路线和道路遮挡。
    selected = {}
    for (col,row),options in sorted(candidates.items()):
        bitmap = raster(tiles,col,row)
        for _,x,y,level in sorted(options,reverse=True):
            box = bitmap.crop((x-22,y-12,x+23,y+13))
            if any(rgb in ((0,255,255),(0,255,0),(255,255,255)) for _,rgb in box.getcolors()):
                continue
            gx,gy = col*64+x,row*64+y
            if any(abs(gx-a)<85 and abs(gy-b)<52 for a,b in selected.values()):
                continue
            selected[col,row] = gx,gy
            tiles.labels[col,row] = (x,y,level)
            break


def compile_map(gpx, dem, osm, interval, scale, tolerance=.65, corridor=0, *, route_labels=False):
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("无效简化容差")
    routes = list(tracks(gpx))
    if not routes or not scale >= 0.1:
        raise ValueError("缺少连续轨迹点或比例尺无效")
    xs, ys = zip(*(p for route in routes for p in route))
    lon, lat = (min(xs)+max(xs))/2, (min(ys)+max(ys))/2
    sy = 111320/scale
    sx = sy*math.cos(math.radians(lat))

    def project(p):
        return 128+(p[0]-lon)*sx, 128+(lat-p[1])*sy

    if not math.isfinite(corridor) or corridor < 0 or not math.isfinite(scale):
        raise ValueError("无效走廊宽度或比例尺")
    if not corridor and any(abs(v-128)>128 for r in routes for p in r for v in project(p)):
        raise ValueError("轨迹超出范围，请增大 --scale")
    if corridor:
        import numpy as np
        with np.load(dem) as data:
            west, south, east, north = data['bounds']
            if not np.isfinite(data['z']).all():
                raise ValueError("DEM 有缺测值")
        pad = corridor*1.01/scale  # 为局部投影误差保留余量
        if not (west <= min(xs)-pad/sx and east >= max(xs)+pad/sx and
                south <= min(ys)-pad/sy and north >= max(ys)+pad/sy):
            raise ValueError("DEM 未覆盖路线走廊")
        tiles = Tiles()
        for route in routes:
            for a,b in zip(route, route[1:]):
                for key in cells(project(a),project(b),pad):
                    tiles.setdefault(key, [])
                    if len(tiles)>2000 or max(map(abs,key))>4095:
                        raise ValueError("路线走廊过大")
    else:
        tiles = Tiles({(i%4,i//4): [] for i in range(16)})
    candidates = {}
    layers = [(0,c,level) for level,c in contour_levels(dem,interval)]
    layers.extend((kind,line,None) for kind,line in roads(osm))
    layers.extend((3,r,None) for r in routes)
    for kind,line,level in layers:
        if len(line) < 2:
            continue
        points = simplify(list(map(project, line)), tolerance)
        for a, b in zip(points, points[1:]):
            for x,y in cells(a,b):
                tile = tiles.get((x,y))
                if tile is None:
                    continue
                coords = clip(a, b, 64*x, 64*y)
                if coords:
                    tile.append(pack(kind, coords))
                    if kind==0 and -500<=level<=9000 and abs(level-round(level))<1e-6:
                        ax,ay,bx,by = coords
                        u,v = round((ax+bx)/2),round((ay+by)/2)
                        if u<=40 and v<=50 and (route_labels or (23<=u and 13<=v)):
                            score = abs(bx-ax)-abs(by-ay)*.4
                            candidates.setdefault((x,y),[]).append((score,u,v,round(level)))
    if max(map(len, tiles.values())) > 400 or (not corridor and sum(map(len, tiles.values())) > 800):
        raise ValueError("地图过密，请裁剪数据或增大等高距")
    if not any(w >> 28 == 3 for tile in tiles.values() for w in tile):
        raise ValueError("轨迹小于像素精度")
    if route_labels:
        from tools.route_labels import prioritize
        if len(routes)!=1 or not corridor or scale!=4:
            raise ValueError('沿线标注仅支持单路线四米走廊')
        prioritize(tiles,candidates,(lon,lat,sx,sy),routes[0],dem)
    else:
        choose_labels(tiles,candidates)
    return (lon, lat, sx, sy), tiles


COLORS = ['#aa5500', 'white', '#00ff00', '#00ffff']


def raster(tiles, col, row):
    """整倍率直接拼图。使用邻块补齐跨边界的端点与粗轨迹。"""
    image = Image.new('RGB', (64, 64), 'black')
    draw = ImageDraw.Draw(image)
    layers = [[], [], [], []]
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for word in tiles.get((col+dx, row+dy), ()):
                kind, coords = unpack(word)
                offsets = [dx*64, dy*64]*2
                layers[kind].append([v+offset for v,offset in zip(coords,offsets)])
    for kind, lines in enumerate(layers):
        for line in lines:
            draw.line(line, COLORS[kind], 3 if kind==3 else 1)
    return image


def export(params, tiles, replay, dem, target=Path('build'), *, overlay=False):
    target.mkdir(exist_ok=True)
    lon, lat, sx, sy = params
    code = f'module Offline {{\n const LON={lon}d; const LAT={lat}d; const SX={sx}d; const SY={sy}d;\n'
    start = replay[0] if replay and ((2,2) not in tiles or len(tiles)!=16) else (lon,lat)
    code += f' const START_X={round(128+(start[0]-lon)*sx)}; const START_Y={round(128+(lat-start[1])*sy)}; const MPP={111320/sy}d;\n'
    resources = ['<jsonDataResources>']
    index = []
    bitmaps = ['<drawables>']
    folder = target/'tiles'
    folder.mkdir(exist_ok=True)
    nav,distances,indices = export_navigation(folder,params,replay)
    code += nav + export_climbs(folder,dem,replay,distances)
    for i, ((x,y), lines) in enumerate(tiles.items()):
        if overlay:
            lines=[word for word in lines if word>>28==3]
            if not lines and (x,y) not in tiles.labels:
                continue
            resources.append(f'<jsonData id="tile{i}">{lines}</jsonData>')
            index.append((y*10000+x,f'Rez.JsonData.tile{i}'))
            continue
        resources.append(f'<jsonData id="tile{i}">{lines}</jsonData>')
        index.append((y*10000+x,f'vector ? Rez.JsonData.tile{i} : Rez.Drawables.b{i}'))
        raster(tiles, x, y).save(folder/f'b{i}.png')
        bitmaps.append(f'<bitmap compress="true" automaticPalette="true" id="b{i}" filename="b{i}.png"/>')
    bitmaps.append('</drawables>')
    (folder/'bitmaps.xml').write_text('\n'.join(bitmaps))
    resources.append('</jsonDataResources>')
    (target/'tiles/tiles.xml').write_text('\n'.join(resources))
    code += lookup('tile',index,vector=True)
    labels = [(row*10000+col,((level+500)<<12)|(y<<6)|x)
              for (col,row),(x,y,level) in tiles.labels.items()]
    code += f' const LABEL_COUNT={len(labels)};\n'
    code += lookup('contour',labels)+'}\n'
    samples = []
    # 密集路线只将保留点写入模拟器测试夹具，地图及高程仍使用全部点。
    for i in indices:
        (x,y),distance = replay[i],distances[i]
        px, py = round(128+(x-lon)*sx), round(128+(lat-y)*sy)
        samples.append(f"[{x}d,{y}d,{px},{py},{round(distance)}]")
    # 测试夹具分页，避免整条 GPX 坐标数组掩盖地图缓存的内存变化。
    code += "(:test)\nclass ReplayData {\n"
    code += f" static function count() {{ return {len(samples)}; }}\n"
    code += " static function page(offset) {\n"
    for offset in range(0, len(samples), 32):
        code += f"  if (offset=={offset}) {{ return part{offset}(); }}\n"
    code += "  return [];\n }\n"
    for offset in range(0, len(samples), 32):
        code += f" static function part{offset}() {{ return [\n"
        code += ",\n".join(samples[offset:offset+32]) + "\n ]; }\n"
    code += "}\n"
    (target/'generated').mkdir(exist_ok=True)
    (target/'generated/Offline.mc').write_text(code)
    xs, ys = zip(*tiles)
    width, height = (max(xs)-min(xs)+1)*64, (max(ys)-min(ys)+1)*64
    factor = min(1, 2048/max(width,height))
    image = Image.new('RGB', (round(width*factor)+4, round(height*factor)+4), 'black')
    draw = ImageDraw.Draw(image)
    for (col,row), tile in tiles.items():
        offsets = [64*(col-min(xs)), 64*(row-min(ys))]*2
        for word in tile:
            kind, coords = unpack(word)
            draw.line([2+round((x+y)*factor) for x, y in zip(coords, offsets)],
                      COLORS[kind], 3 if kind==3 else 1)
    mask = Image.new('L', image.size)
    ImageDraw.Draw(mask).ellipse((0,0,259,259), fill=255)
    if image.size == (260,260):
        image.putalpha(mask)
    image.save(target/'preview.png')
    print(len(tiles), '块，',sum(map(len,tiles.values())), '条线段，单块最多', max(map(len, tiles.values())))
    return indices


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for name in ('gpx', 'dem', 'osm'):
        parser.add_argument(name)
    parser.add_argument('--interval', type=float, default=20)
    parser.add_argument('--scale', type=float, default=8)
    parser.add_argument("--tolerance", type=float, default=.65)
    parser.add_argument("--corridor", type=float, default=0)
    args = parser.parse_args()
    export(*compile_map(**vars(args)), replay=next(tracks(args.gpx)),dem=args.dem)
