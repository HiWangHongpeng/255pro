"""在仓库根目录用 python -m tools.compare_climbs 运行三条路线的 DEM 交叉核对。"""
from pathlib import Path
import math
import xml.etree.ElementTree as ET
import numpy as np
from PIL import Image
from maps import tracks
from climbs import analyze, heights, resample
from tools.check_elevation import interpolate


def compare(folder):
    route = np.array(next(tracks(folder/'route.gpx')))
    scale = 111320 * np.array([math.cos(math.radians((route[:,1].min()+route[:,1].max())/2)),1])
    distances = np.r_[0,np.cumsum(np.linalg.norm(np.diff(route,axis=0)*scale,axis=1))]
    x,lon,lat = resample(route,distances)
    z = heights(folder/'map.npz',lon,lat)
    with Image.open(folder/'cop.tif') as image:
        dx,dy,_ = image.tag_v2[33550]
        _,_,_,west,north,_ = image.tag_v2[33922]
        ref = interpolate(np.asarray(image),(lon-west)/dx,(north-lat)/dy)
    _,up,_,hills = analyze(x,z)
    other = analyze(x,ref)[1]
    points = ET.parse(folder/'route.gpx').findall('.//{*}trkpt')
    if len(points)!=len(route):
        raise ValueError('需要单段 GPX')
    ele = np.array([float(p.find('{*}ele').text) for p in points])
    recorded = analyze(x,np.interp(x,distances,ele))[1]
    print(folder,round(x[-1]),'m, 爬坡段',len(hills),'Skadi / Copernicus / GPX')
    for pct in (0,25,50,75):
        point = x[-1]*pct/100
        a,b = np.interp(point,x,up),np.interp(point,x,other)
        c = np.interp(point,x,recorded)
        print(f'{pct}% {a:.1f} / {b:.1f} / {c:.1f} 两 DEM 差 {abs(a-b):.1f} m', '符合差值范围' if abs(a-b)<=max(30,b*.1) else '超差')


if __name__=='__main__':
    for sample in ('real','long','hk'):
        compare(Path('build')/sample)
