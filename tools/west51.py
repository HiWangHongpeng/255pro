"""由固定北京 OSM 道路片段重建连续 51 公里测试 GPX，不是实地通行指南。"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from bundle import digest
from tools.activity_fit import distance_m
from tools.beijing_route import PBF

MANIFEST=Path(__file__).with_suffix('.json')
TITLE='北京西山 51 公里制图测试'


def join(legs,ways):
    """片段可从道路中间进入，必须在同一个 OSM 节点换道。"""
    out=[]
    seen=set()
    for way,start,finish in legs:
        if way not in ways or start==finish:
            raise ValueError('道路缺失或端点相同')
        line=ways[way]
        refs=[p[0] for p in line]
        if refs.count(start)!=1 or refs.count(finish)!=1:
            raise ValueError('道路端点缺失或方向不明确')
        i,j=refs.index(start),refs.index(finish)
        part=line[i:j+1] if i<j else line[j:i+1][::-1]
        if out:
            if out[-1]!=part[0]:
                raise ValueError('相邻路段节点或坐标不符，拒绝跨断点连接')
            part=part[1:]
        for p in part:
            if p[0] in seen:
                raise ValueError('测试路线出现重复节点')
            seen.add(p[0])
            out.append(p)
    if not out:
        raise ValueError('测试路线为空')
    return out


def usable(tags):
    blocked={'private','no','customers','destination','permit','agricultural','forestry'}
    return (tags.get('highway') in ('path','track','footway','steps')
            and not any(tags.get(k) in blocked for k in ('access','foot'))
            and not any(tags.get(k) for k in ('oneway:foot','access:conditional','foot:conditional'))
            and tags.get('area')!='yes' and tags.get('sac_scale','hiking') in ('hiking','mountain_hiking')
            and tags.get('trail_visibility') not in ('no','bad','horrible'))


def encode(track):
    root=ET.Element('gpx',version='1.1',creator='FR255 Pro OSM route sample',
                    xmlns='http://www.topografix.com/GPX/1/1')
    meta=ET.SubElement(root,'metadata')
    ET.SubElement(meta,'desc').text='© OpenStreetMap contributors · ODbL · Geofabrik · 西山路网制图与模拟测试，非实测，通行条件未核实，请勿据此出行'
    ET.SubElement(meta,'link',href='https://www.openstreetmap.org/')
    trk=ET.SubElement(root,'trk')
    ET.SubElement(trk,'name').text=TITLE
    seg=ET.SubElement(trk,'trkseg')
    for _,lon,lat in track:
        ET.SubElement(seg,'trkpt',lon=f'{lon:.7f}',lat=f'{lat:.7f}')
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)


def generate(pbf=PBF):
    import osmium
    manifest=json.loads(MANIFEST.read_text())
    if digest(pbf)!=manifest['pbf']:
        raise ValueError('请使用与西山样本匹配的北京 OSM 快照')
    legs=manifest['legs']
    ids=[w for w,_,_ in legs]
    source=osmium.FileProcessor(pbf).with_locations().with_filter(
        osmium.filter.EntityFilter(osmium.osm.WAY)).with_filter(osmium.filter.IdFilter(ids))
    ways={}
    types=Counter()
    for w in source:
        if not usable(w.tags):
            raise ValueError(f'道路 {w.id} 需要核实')
        types[w.tags['highway']]+=1
        ways[w.id]=[(p.ref,p.lon,p.lat) for p in w.nodes]
    route=join(legs,ways)
    raw=encode(route)
    if len(route)!=manifest['nodes'] or sha256(raw).hexdigest()!=manifest['gpx']:
        raise ValueError('重建的路段与测试轨迹不符')
    nodes=osmium.FileProcessor(pbf,osmium.osm.NODE).with_filter(osmium.filter.IdFilter([p[0] for p in route]))
    barriers=Counter()
    for n in nodes:
        if n.tags.get('barrier'):
            barriers[n.tags['barrier']]+=1
        if any(n.tags.get(k) in ('no','private','permit') for k in ('access','foot')):
            raise ValueError(f'路线经过受限节点 {n.id}')
    steps=[distance_m((y,x),(v,u)) for (_,x,y),(_,u,v) in zip(route,route[1:])]
    if min(steps)<=0 or sum(steps)<50000:
        raise ValueError('路线长度或相邻点间距异常')
    return raw,dict(pbf=manifest['pbf'],gpx=manifest['gpx'],legs=len(legs),ways=types,
                    barriers=barriers,points=len(route),sphere_m=round(sum(steps),2),longest_m=round(max(steps),2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    args=p.parse_args()
    data,report=generate()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('xb') as f:
        f.write(data)
    print(json.dumps(report,indent=2))
