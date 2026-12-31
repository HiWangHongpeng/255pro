"""从 OSM 重建岔路，检查制图结果是否保留了每条支路在路口附近的第一段。"""
from collections import defaultdict
import xml.etree.ElementTree as ET

from maps import clip, pack, unpack


def audit(path, params, tiles):
    lon, lat, sx, sy = params
    doc = ET.parse(path)
    xy = {p.get('id'):(128+(float(p.get('lon'))-lon)*sx,128+(lat-float(p.get('lat')))*sy)
          for p in doc.findall('node')}
    # 用原始相邻节点数判断岔路，不依赖制图器的共享节点判断或简化结果。
    neighbors = defaultdict(set)
    edges = defaultdict(set)
    for way in doc.findall('way'):
        highway = way.find("tag[@k='highway']")
        if highway is None:
            continue
        kind = 2 if highway.get('v') in ('path','footway','steps','bridleway') else 1
        ids = [nd.get('ref') for nd in way.findall('nd')]
        for a,b in zip(ids,ids[1:]):
            if a == b:
                continue
            if a not in xy or b not in xy:
                raise ValueError('核对岔路时道路缺少节点')
            neighbors[a].add(b)
            neighbors[b].add(a)
            # 与原始方向一致，避免反向裁剪在半像素处产生舍入差异。
            edges[a].add((a,b,kind))
            edges[b].add((a,b,kind))

    links = defaultdict(set)
    for (col,row),words in tiles.items():
        for word in words:
            kind,(x,y,u,v) = unpack(word)
            if kind in (1,2):
                a,b = (64*col+x,64*row+y),(64*col+u,64*row+v)
                links[a].add(b)
                links[b].add(a)

    pixels = {k:tuple(map(round,v)) for k,v in xy.items()}
    interior = eligible = joined = 0
    expected = set()
    for node, refs in neighbors.items():
        if len(refs)<3:
            continue
        x,y = pixels[node]
        # 局部检查框离制图边缘至少三个像素，避免把地图范围之外的支路当作缺失。
        local = {((x+i)//64,(y+j)//64) for i in (-3,3) for j in (-3,3)}
        if not local.issubset(tiles):
            continue
        interior += 1
        if len({pixels[k] for k in refs}-{(x,y)})>=3:
            eligible += 1
            if len(links[x,y])>=3:
                joined += 1
        for a,b,kind in edges[node]:
            for col,row in local:
                coords = clip(xy[a],xy[b],col*64,row*64)
                if coords:
                    expected.add(((col,row),pack(kind,coords)))
    missing = sum(word not in tiles[key] for key,word in expected)
    return dict(interior=interior, eligible=eligible, joined=joined,
                first_segments=len(expected), missing_segments=missing)


def verify(path, params, tiles):
    result = audit(path, params, tiles)
    if result['missing_segments']:
        raise ValueError(f"OSM 岔路缺少 {result['missing_segments']} 段道路或山径，请检查路网简化")
    return result
