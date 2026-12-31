"""在同一批北京路网上统计像素取整损失。只衡量制图投影前后相邻节点能否区分。"""
import json
from pathlib import Path
from tools.beijing import Grid,layer
from tools.beijing_hd import Detail
from bundle import digest


def measure(ways):
    city=Detail()
    grids={'standard':Grid(12),'hd':city,'lite':Grid(24)}
    counts={k:dict(pairs=0,standard=0,hd=0,lite=0,recovered=0) for k in ('trails','roads')}
    for kind,nodes in ways:
        if kind not in (4,5,6,7):
            continue
        row=counts['trails' if kind==4 else 'roads']
        previous=None
        for point in nodes:
            if not city.includes(*point,155):
                previous=None
                continue
            if point==previous:
                continue
            if previous is not None:
                row['pairs']+=1
                same={k:g.point(*previous)==g.point(*point) for k,g in grids.items()}
                for key,collapsed in same.items():
                    row[key]+=collapsed
                row['recovered']+=int(same['standard'] and not same['hd'])
            previous=point
    return counts


def compare(pbf):
    import osmium
    def ways():
        for way in osmium.FileProcessor(str(pbf)).with_locations().with_filter(osmium.filter.EntityFilter(osmium.osm.WAY)):
            kind=layer(way.tags)
            if kind in (4,5,6,7):
                yield kind,((node.lon,node.lat) for node in way.nodes)
    return dict(pbf=digest(pbf),counts=measure(ways()))


if __name__=='__main__':
    import sys
    print(json.dumps(compare(Path(sys.argv[1])),indent=2))
