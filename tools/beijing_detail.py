"""在同一批北京路网上统计像素取整损失。只衡量制图投影前后相邻节点能否区分。"""
import json
from pathlib import Path
from tools.beijing import Grid,layer
from tools.beijing_hd import Detail
from bundle import digest


def measure(ways,*,full=False):
    city=Detail()
    grids={'standard':Grid(12),'hd':city,'lite':Grid(24)}
    if full:
        grids['full']=Grid(4)
    counts={k:dict(pairs=0,recovered=0,**dict.fromkeys(grids,0)) for k in ('trails','roads')}
    for kind,nodes in ways:
        if kind not in (4,5,6,7):
            continue
        row=counts['trails' if kind==4 else 'roads']
        previous=None
        for point in nodes:
            if not full and not city.includes(*point,155):
                previous=None
                continue
            if point==previous:
                continue
            if previous is not None:
                row['pairs']+=1
                same={k:g.point(*previous)==g.point(*point) for k,g in grids.items()}
                if full:
                    # 增强版仅在两个节点都能进入内层时使用城区网格。
                    if not (city.includes(*point,155) and city.includes(*previous,155)):
                        same['hd']=same['standard']
                for key,collapsed in same.items():
                    row[key]+=collapsed
                row['recovered']+=int(same['standard'] and not same['full' if full else 'hd'])
            previous=point
    return counts


def compare(pbf,*,full=False):
    import osmium
    def ways():
        for way in osmium.FileProcessor(str(pbf)).with_locations().with_filter(osmium.filter.EntityFilter(osmium.osm.WAY)):
            kind=layer(way.tags)
            if kind in (4,5,6,7):
                yield kind,((node.lon,node.lat) for node in way.nodes)
    return dict(pbf=digest(pbf),counts=measure(ways(),full=full))


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pbf',type=Path)
    parser.add_argument('--full',action='store_true')
    args=parser.parse_args()
    print(json.dumps(compare(args.pbf,full=args.full),indent=2))
