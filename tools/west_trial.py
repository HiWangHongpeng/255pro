"""真实西山 OSM 路网的两个一公里连续回放。速度为合成数据，不用于出行。"""
import argparse
from datetime import datetime,timedelta
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from bundle import digest,verify_archive
from maps import tracks
from tools.nav_trials import geometry
from tools.sim_elevation import with_heights
from tools.west51 import MANIFEST

SECONDS=200
START={'map':33200,'control':33200,'small':49600}
PLAN=dict(start=-400,play=0,lap=100000,stop=200000,save=200400)


def trajectory(gpx,origin,seconds=SECONDS):
    if digest(gpx)!=json.loads(MANIFEST.read_text())['gpx']:
        raise ValueError('需要固定的西山 51 公里路线')
    line=np.asarray(next(tracks(gpx)))
    distance=np.r_[0,np.cumsum(np.linalg.norm(np.diff(geometry(line),axis=0),axis=1))]
    along=origin+np.arange(seconds+6)*5
    if along[-1]>distance[-1] or origin<0:
        raise ValueError('模拟里程越界')
    positions=np.stack([np.interp(along,distance,col) for col in line.T],axis=1)
    root=ET.Element('gpx',version='1.1',creator='FR255 Pro simulator',
                    xmlns='http://www.topografix.com/GPX/1/1')
    seg=ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
    for i,(lon,lat) in enumerate(positions):
        p=ET.SubElement(seg,'trkpt',lat=f'{lat:.10f}',lon=f'{lon:.10f}')
        ET.SubElement(p,'time').text=(datetime(2025,1,1)+timedelta(seconds=i)).isoformat()+'Z'
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)


def programs(city,small,gpx):
    pair=[]
    for folder in (city,small):
        meta=verify_archive(folder/'FR255-Pro.zip',gpx)
        if (digest(folder/'field.prg')!=meta['programs']['field.prg']['sha256']
                or digest(folder/meta['beta']['filename'])!=meta['beta']['sha256']):
            raise ValueError('现场测试程序与归档不符')
        pair.append(meta)
    a,b=pair
    if ('basemap' not in a or 'basemap' in b or a['interval_m']!=20 or a['corridor_m']!=250 or
            any(a[k]!=b[k] for k in ('gpx','inputs','interval_m','corridor_m','layers','navigation','elevation','coverage'))
            or a['beta']['signer_sha256']!=b['beta']['signer_sha256']):
        raise ValueError('两个版本的西山路线或输入不一致')
    return a,b


def fixtures(city,small,gpx):
    a,b=programs(city,small,gpx)
    for slot,meta in [('map',a),('small',b)]:
        raw=with_heights(trajectory(gpx,START[slot]),meta,Path('build/cache'))
        with (city/'west'/(slot+'.gpx')).open('xb') as f:
            f.write(raw)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('city','small','gpx'):
        parser.add_argument(key,type=Path)
    args=parser.parse_args()
    fixtures(args.city,args.small,args.gpx)
