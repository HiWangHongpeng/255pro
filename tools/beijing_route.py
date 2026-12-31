"""从已下载的北京 Geofabrik 提取文件读取路网，生成两个可复测的连续 OSM 路段。"""
import argparse
from pathlib import Path
import xml.etree.ElementTree as ET

from bundle import digest

BASE=Path('build/beijing')
PBF=BASE/'beijing.osm.pbf'
POLYGON=BASE/'beijing.poly'
SOURCE='https://download.geofabrik.de/asia/china/beijing-latest.osm.pbf'
# 以成员 ID 定位区间，防止上游重排后按固定数组下标误取其他支路。
SECTIONS={
    'xishan':('西山三峰路线连续段',16205150,1198549576,1198549583,1957701408,1957652172,35),
    'ring':('环二环绿道北段',19799028,301652842,1450785254,3057349996,13305664861,32),
}


def section(members,first,last,count):
    starts=[i for i,m in enumerate(members) if m[1]==first and m[0]=='w']
    choices=[members[i:i+count] for i in starts if i+count<=len(members) and members[i+count-1][1]==last]
    if len(choices)!=1 or any(t!='w' or role not in ('','route') for t,_,role in choices[0]):
        raise ValueError('OSM 路线成员已变化，请重新核对起终点与路段')
    return [ref for _,ref,_ in choices[0]]


def join(ids,ways,start,end):
    track=[]
    current=start
    for ref in ids:
        if ref not in ways:
            raise ValueError(f'路线缺少道路 {ref}')
        line=ways[ref]
        if len(line)<2 or line[0][0]==line[-1][0]:
            raise ValueError(f'无法确定道路方向 {ref}')
        if line[-1][0]==current:
            line=line[::-1]
        if line[0][0]!=current:
            raise ValueError(f'道路 {ref} 与前段不连续，拒绝跨缺口连线')
        track.extend(line[1:] if track else line)
        current=line[-1][0]
    if not track or current!=end:
        raise ValueError('路线终点不符')
    return track


def sample(key,out,pbf=PBF):
    import osmium
    title,relation,first,last,start,end,count=SECTIONS[key]
    selected=osmium.FileProcessor(pbf,osmium.osm.RELATION).with_filter(osmium.filter.IdFilter([relation]))
    ids=None
    for rel in selected:
        if rel.tags.get('route') in ('hiking','foot'):
            ids=section([(m.type,m.ref,m.role) for m in rel.members],first,last,count)
    if not ids:
        raise ValueError('提取文件未找到指定的步行路线')
    ways={}
    source=osmium.FileProcessor(pbf).with_locations().with_filter(
        osmium.filter.EntityFilter(osmium.osm.WAY)).with_filter(osmium.filter.IdFilter(ids))
    for w in source:
        if (not w.tags.get('highway') or w.tags.get('highway') in ('construction','proposed','motorway')
                or any(w.tags.get(k) in ('no','private') for k in ('foot','access'))):
            raise ValueError(f'请复核道路通行条件 {w.id}')
        ways[w.id]=[(n.ref,n.lon,n.lat) for n in w.nodes]
    track=join(ids,ways,start,end)
    root=ET.Element('gpx',version='1.1',creator='FR255 Pro OSM route sample',
                    xmlns='http://www.topografix.com/GPX/1/1')
    meta=ET.SubElement(root,'metadata')
    ET.SubElement(meta,'desc').text='© OpenStreetMap contributors · ODbL · Geofabrik · 制图样本，未核实通行条件'
    ET.SubElement(meta,'link',href=f'https://www.openstreetmap.org/relation/{relation}')
    trk=ET.SubElement(root,'trk')
    ET.SubElement(trk,'name').text=title
    seg=ET.SubElement(trk,'trkseg')
    for _,lon,lat in track:
        ET.SubElement(seg,'trkpt',lon=f'{lon:.7f}',lat=f'{lat:.7f}')
    out.parent.mkdir(parents=True,exist_ok=True)
    with out.open('xb') as stream:
        ET.ElementTree(root).write(stream,encoding='utf-8',xml_declaration=True)
    return len(track)


def validate_area(bounds,polygon):
    from shapely.geometry import Polygon,box
    lines=[s.strip() for s in polygon.read_text().splitlines() if s.strip()]
    if len(lines)<8 or lines[-2:]!=['END','END'] or lines[1].startswith('!'):
        raise ValueError('北京提取边界格式不符')
    points=[tuple(map(float,line.split())) for line in lines[2:-2]]
    if any(len(p)!=2 for p in points) or points[0]!=points[-1]:
        raise ValueError('需要单个闭合的北京提取边界')
    region=Polygon(points)
    if not region.is_valid or not region.covers(box(*bounds)):
        raise ValueError('路线与制图缓冲区未完全落在北京提取边界内，请改用常规模式')


def extract(bounds,out,offline):
    """保留与外接框相交的道路及其完整引用，跨越框边界时不产生伪造节点。"""
    try:
        import osmium
    except ImportError as exc:
        raise ValueError('北京路网模式需要安装 osmium') from exc
    if not PBF.is_file() or not POLYGON.is_file():
        if offline:
            raise ValueError('北京本地缓存缺少 beijing.osm.pbf 或 beijing.poly')
        from tools.beijing_build import download_osm
        download_osm()
    try:
        validate_area(bounds,POLYGON)
    except ImportError as exc:
        raise ValueError("北京路网模式需要安装 shapely") from exc
    hashes={p.name:digest(p) for p in (PBF,POLYGON)}
    west,south,east,north=bounds
    root=ET.Element('osm',version='0.6',generator='FR255 Pro local extract')
    nodes={}
    ways=[]
    source=osmium.FileProcessor(PBF).with_locations().with_filter(
        osmium.filter.EntityFilter(osmium.osm.WAY)).with_filter(osmium.filter.KeyFilter('highway'))
    for way in source:
        line=[(n.ref,n.lon,n.lat) for n in way.nodes]
        if len(line)<2:
            continue
        refs,x,y=zip(*line)
        if min(x)>east or max(x)<west or min(y)>north or max(y)<south:
            continue
        for ref,lon,lat in line:
            nodes[ref]=(lon,lat)
        ways.append((way.id,way.tags['highway'],refs))
    for ref,(lon,lat) in nodes.items():
        ET.SubElement(root,'node',id=str(ref),lon=f'{lon:.7f}',lat=f'{lat:.7f}')
    for ref,category,refs in ways:
        feature=ET.SubElement(root,'way',id=str(ref))
        for node in refs:
            ET.SubElement(feature,'nd',ref=str(node))
        ET.SubElement(feature,'tag',k='highway',v=category)
    if not ways or any(hashes[p.name]!=digest(p) for p in (PBF,POLYGON)):
        raise ValueError('未提取到道路或操作期间北京数据源发生变化')
    ET.ElementTree(root).write(out,encoding='utf-8',xml_declaration=True)
    return hashes


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sample',choices=SECTIONS)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    print(args.output,sample(args.sample,args.output),'点')
