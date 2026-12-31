"""独立核对二米图层的来源、原图保留情况与道路相邻节点损失。"""
import argparse
from collections import Counter
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from PIL import Image

from bundle import digest
from tools.beijing import Grid,layer
from tools.beijing_center import Center
from tools.beijing_hd import OFFSET
from tools.beijing_resources import check
from tools.label_trial import read


def measure(ways):
    outer,inner = Grid(4),Center()
    result = {k:dict(pairs=0,outer=0,inner=0,recovered=0,lost=0) for k in ('roads','trails')}
    for kind,points in ways:
        if kind not in (4,5,6,7):
            continue
        row = result['trails' if kind==4 else 'roads']
        prev = None
        for pt in points:
            if not inner.includes(*pt):
                prev = None
                continue
            if prev is not None and prev!=pt:
                merged = outer.point(*pt)==outer.point(*prev)
                zoomed = inner.point(*pt)==inner.point(*prev)
                row['pairs']+=1
                row['outer']+=merged
                row['inner']+=zoomed
                row['recovered']+=int(merged and not zoomed)
                row['lost']+=int(not merged and zoomed)
            prev = pt
    return result


def ways(pbf):
    import osmium
    for way in osmium.FileProcessor(str(pbf)).with_locations().with_filter(osmium.filter.EntityFilter(osmium.osm.WAY)):
        kind = layer(way.tags)
        if kind in (4,5,6,7):
            yield kind,((n.lon,n.lat) for n in way.nodes)


def audit(city,base,pbf):
    new,old = [read(p/'report.json') for p in (city,base)]
    grid,inner = Grid(4),Center()
    if (new['outer_sha256']!=old['resource_sha256'] or old['mpp']!=4 or 'detail' in old or
            new['pbf']!=old['pbf'] or digest(pbf)!=old['pbf'] or
            new['dem']!=old['dem'] or new['labels']!=old['labels'] or
            digest(city/'labels.json')!=old['labels']['index']):
        raise ValueError('两层图源不匹配')
    for path in (city,base):
        check(path)
    keys = {int(item.get('id')[1:]) for item in ET.parse(base/'tiles/bitmaps.xml').getroot()}
    for key in keys:
        name = f'tiles/b{key}.png'
        if digest(base/name)!=digest(city/name):
            raise ValueError('全市图块改变')
    hidden = []
    for key,x,y,h,*_ in read(city/'labels.json')['rows']:
        lon = new['west']+(key%grid.cols*grid.side+x)/grid.sx
        lat = new['north']-(key//grid.cols*grid.side+y)/grid.sy
        if inner.includes(lon,lat,0):
            hidden.append([key,x,y,h])
    pixels = Counter()
    smallest = inner.side**2
    for row in range(inner.rows):
        for col in range(inner.cols):
            key = OFFSET+row*grid.cols+col
            with Image.open(city/f'tiles/b{key}.png') as im:
                hist = im.histogram()
            if not sum(hist[4:8]):
                raise ValueError('中心城区出现无道路空白块')
            smallest = min(smallest,sum(hist[4:8]))
            pixels.update({i:n for i,n in enumerate(hist) if n})
    return dict(pbf=new['pbf'],outer_sha256=new['outer_sha256'],resource_sha256=new['resource_sha256'],
                unchanged_tiles=len(keys),labels_inside=hidden,minimum_road_pixels=smallest,
                inner_pixels=dict(sorted(pixels.items())),counts=measure(ways(pbf)))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('city','base','pbf','output'):
        parser.add_argument(arg,type=Path)
    a = parser.parse_args()
    a.output.write_text(json.dumps(audit(a.city,a.base,a.pbf),indent=2)+'\n')
