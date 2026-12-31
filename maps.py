"""编译 2 km 量级离线地图，图层顺序为等高线、道路、山径、轨迹。"""
import argparse
import math
from pathlib import Path
import xml.etree.ElementTree as ET
from PIL import Image, ImageDraw
from terrain import contours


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
    for way in root.findall('way'):
        tag = way.find("tag[@k='highway']")
        if tag is None:
            continue
        kind = 2 if tag.get('v') in ('path', 'footway', 'steps', 'bridleway') else 1
        line = []
        for ref in way.findall('nd'):
            p = nodes.get(ref.get('ref'))
            if p is None:
                yield kind, line
                line = []
            else:
                line.append(p)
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


def compile_map(gpx, dem, osm, interval, scale, tolerance=.65):
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("无效简化容差")
    routes = list(tracks(gpx))
    if not routes or not scale > 0:
        raise ValueError("缺少连续轨迹点或比例尺无效")
    xs, ys = zip(*(p for route in routes for p in route))
    lon, lat = (min(xs)+max(xs))/2, (min(ys)+max(ys))/2
    sy = 111320/scale
    sx = sy*math.cos(math.radians(lat))

    def project(p):
        return 128+(p[0]-lon)*sx, 128+(lat-p[1])*sy

    if any(abs(v-128)>128 for r in routes for p in r for v in project(p)):
        raise ValueError("轨迹超出范围，请增大 --scale")
    tiles = [[] for _ in range(16)]
    layers = [(0, c) for c in contours(dem, interval)]
    layers.extend(roads(osm))
    layers.extend((3, r) for r in routes)
    for kind, line in layers:
        if len(line) < 2:
            continue
        points = simplify(list(map(project, line)), tolerance)
        for a, b in zip(points, points[1:]):
            for i, tile in enumerate(tiles):
                coords = clip(a, b, 64*(i%4), 64*(i//4))
                if coords:
                    tile.append(pack(kind, coords))
    if sum(map(len, tiles)) > 800 or max(map(len, tiles)) > 200:
        raise ValueError("地图过密，请裁剪数据或增大等高距")
    if not any(w >> 28 == 3 for tile in tiles for w in tile):
        raise ValueError("轨迹小于像素精度")
    return (lon, lat, sx, sy), tiles


def export(params, tiles, replay=()):
    target = Path('build')
    target.mkdir(exist_ok=True)
    lon, lat, sx, sy = params
    code = f'module Offline {{\n const LON={lon}d; const LAT={lat}d; const SX={sx}d; const SY={sy}d;\n'
    code += ' function tiles() { return [\n' + ',\n'.join(map(str, tiles)) + '\n]; }\n}\n'
    # 测试构建专用，最多取第一段的前 200 点。期望坐标由 Python 独立计算。
    samples = []
    for x, y in replay[:200]:
        px, py = round(128+(x-lon)*sx), round(128+(lat-y)*sy)
        samples.append(f"[{x}d,{y}d,{px},{py}]")
    code += "(:test)\nclass ReplayData { static function points() { return  [\n" + ",\n".join(samples) + "\n]; } }\n"
    (target/'generated').mkdir(exist_ok=True)
    (target/'generated/Offline.mc').write_text(code)
    image = Image.new('RGB', (260, 260), 'black')
    draw = ImageDraw.Draw(image)
    for i, tile in enumerate(tiles):
        for word in tile:
            kind, coords = unpack(word)
            offsets = [2+64*(i%4), 2+64*(i//4)]*2
            draw.line([x+y for x, y in zip(coords, offsets)],
                      ['#aa5500','white','#00ff00','#00ffff'][kind], 3 if kind==3 else 1)
    mask = Image.new('L', image.size)
    ImageDraw.Draw(mask).ellipse((0,0,259,259), fill=255)
    image.putalpha(mask)
    image.save(target/'preview.png')
    print(sum(map(len, tiles)), '条线段')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for name in ('gpx', 'dem', 'osm'):
        parser.add_argument(name)
    parser.add_argument('--interval', type=float, default=20)
    parser.add_argument('--scale', type=float, default=8)
    parser.add_argument("--tolerance", type=float, default=.65)
    args = parser.parse_args()
    export(*compile_map(**vars(args)), replay=next(tracks(args.gpx)))
