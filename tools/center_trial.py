"""选取真实北京 OSM 步道穿越城区二米图边界，生成连续回放。"""
import argparse
from datetime import datetime,timedelta
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from bundle import digest
from tools.nav_trials import geometry
from tools.sim_elevation import with_heights

WAY = 496874403
SECONDS = 200
SPEED = 6
START = 300
SLOTS = ('control','plain','map')


def points(pbf):
    import osmium
    result = []
    class Select(osmium.SimpleHandler):
        def way(self,w):
            if w.id==WAY and w.tags.get('highway')=='footway':
                result.extend((p.lon,p.lat) for p in w.nodes)
    Select().apply_file(str(pbf),locations=True)
    if len(result)<3 or result[0]!=result[-1]:
        raise ValueError('缺少指定闭合步道')
    return result


def trajectory(nodes):
    xy = np.asarray(nodes)
    length = np.r_[0,np.cumsum(np.linalg.norm(np.diff(geometry(xy),axis=0),axis=1))]
    steps = START+np.arange(SECONDS+6)*SPEED
    if steps[-1]>length[-1] or not np.all(np.diff(length)>0):
        raise ValueError('步道长度或节点次序异常')
    route = np.stack([np.interp(steps,length,coord) for coord in xy.T],axis=1)
    root = ET.Element('gpx',version='1.1',creator='FR255 Pro simulator',
                      xmlns='http://www.topografix.com/GPX/1/1')
    segment = ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
    for i,(lon,lat) in enumerate(route):
        point = ET.SubElement(segment,'trkpt',lat=f'{lat:.10f}',lon=f'{lon:.10f}')
        ET.SubElement(point,'time').text = (datetime(2025,1,1)+timedelta(seconds=i)).isoformat()+'Z'
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)


def playback(city,pbf):
    data = json.loads((city/'report.json').read_text())
    if digest(pbf)!=data['pbf']:
        raise ValueError('回放步道需取自制图时的 OSM 文件')
    return with_heights(trajectory(points(pbf)),dict(inputs=data['dem']['tiles']),Path('build/cache'))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('city',type=Path)
    parser.add_argument('pbf',type=Path)
    args = parser.parse_args()
    with (args.city/'center-run/map.gpx').open('xb') as f:
        f.write(playback(args.city,args.pbf))
