"""使用相同的模拟轨迹对照有路线的北京全市字段与纯计时字段。"""
from datetime import datetime,timedelta
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from bundle import digest,verify_archive
from maps import tracks
from tools.beijing_route_trial import trajectory, SECONDS as ROUTE_SECONDS
from tools.nav_trials import geometry,nearest

APPROACH=60
SECONDS=APPROACH+ROUTE_SECONDS


def approach(gpx,goal):
    raw,at=trajectory(gpx,goal)
    route=np.array(next(tracks(gpx)))
    center=(route.min(axis=0)+route.max(axis=0))/2
    scale=np.array([111320*np.cos(np.radians(center[1])),-111320])
    xy=geometry(route)
    points=np.array([(float(p.get('lon')),float(p.get('lat'))) for p in ET.fromstring(raw).findall('.//{*}trkpt')])
    start=(points[0]-center)*scale
    # 从附近 360 米处连续接近，选择与规划线间距最大的方向，防止提前穿过其他路段。
    distance=np.arange(APPROACH,0,-1)*6
    paths=[start+distance[:,None]*[np.cos(a),np.sin(a)] for a in np.arange(16)*np.pi/8]
    path=max(paths,key=lambda a:nearest(a,xy).sum())
    gap=nearest(path,xy)
    if min(gap[:45])<70 or gap[0]<300:
        raise ValueError('没有合适的进线方向')
    root=ET.Element('gpx',version='1.1',creator='FR255 Pro simulator',
                    xmlns='http://www.topografix.com/GPX/1/1')
    seg=ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
    for j,(lon,lat) in enumerate(np.vstack((path/scale+center,points))):
        p=ET.SubElement(seg,'trkpt',lat=f'{lat:.10f}',lon=f'{lon:.10f}')
        ET.SubElement(p,'time').text=(datetime(2025,1,1)+timedelta(seconds=j)).isoformat()+'Z'
    return ET.tostring(root,encoding='utf-8',xml_declaration=True),at,gap.round(2).tolist()


def inputs(folder,gpx,goal):
    meta=verify_archive(folder/'FR255-Pro.zip',gpx)
    if ('basemap' not in meta or digest(folder/'field.prg')!=meta['programs']['field.prg']['sha256']
            or digest(folder/meta['beta']['filename'])!=meta['beta']['sha256']):
        raise ValueError('需要北京全市与 GPX 合并包，程序与清单必须一致')
    raw,at,gap=approach(gpx,goal)
    return meta,raw,at,gap


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('gpx',type=Path)
    parser.add_argument('goal',type=int)
    parser.add_argument('--height',action='store_true',help='使用缓存高程生成三组对照输入')
    args=parser.parse_args()
    meta,raw,at,gap=inputs(args.folder,args.gpx,args.goal)
    if args.height:
        from tools.sim_elevation import with_heights
        raw=with_heights(raw,meta,Path('build/cache'))
    with (args.folder/('height' if args.height else 'paired')/'bj.gpx').open('xb') as f:
        f.write(raw)
    print(SECONDS)
