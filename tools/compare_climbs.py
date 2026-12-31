"""在仓库根目录用 python -m tools.compare_climbs 运行三条路线的 DEM 交叉核对。"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import math
import xml.etree.ElementTree as ET
import numpy as np
from PIL import Image
from maps import tracks
from climbs import analyze, heights, resample, export_climbs
from tools.check_elevation import interpolate


def compare(folder,output=None,*,trial=False):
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
    # 冻结 v0.6 参考算法，避免调整制图算法时同步改变比较基准。
    def baseline(values):
        if not np.isfinite(values).all() or np.min(values)<-500 or np.max(values)>9000:
            raise ValueError('参考高程缺测或无效')
        h = np.convolve(np.pad(values,2,mode='edge'),np.array([1,2,3,2,1])/9,'valid')
        h[0],h[-1] = values[0],values[-1]
        return np.r_[np.cumsum(np.maximum(0,np.diff(h))[::-1])[::-1],0]

    other = baseline(ref)
    points = ET.parse(folder/'route.gpx').findall('.//{*}trkpt')
    if len(points)!=len(route):
        raise ValueError('需要单段 GPX')
    ele = np.array([float(p.find('{*}ele').text) for p in points])
    recorded = baseline(np.interp(x,distances,ele))
    print(folder,round(x[-1]),'m, 爬坡段',len(hills),'Skadi / Copernicus / GPX')
    if output:
        # 读回和手表相同的整数资源。文件只供 DEM 交叉核对，不能替代现场基准。
        dest = output/folder.name/'tiles'
        dest.mkdir(parents=True,exist_ok=True)
        code = export_climbs(dest,folder/'map.npz',route,distances)
        elevation = json.loads((dest.parent/'climbs.json').read_text())
        packed = [v for e in ET.parse(dest/'slopes.xml').getroot() for v in json.loads(e.text)]
        checks = [packed[int(q*(len(packed)-1)+.5)]//1000 for q in (0,.25,.5,.75)]
        if elevation['quarter_remaining_m']!=checks:
            raise ValueError('报告与分块爬坡资源不一致')
        digest = hashlib.sha256((folder/'route.gpx').read_bytes()).hexdigest()
        if trial:
            # 只导出爬坡模块，测试程序不会包含地图或正式字段入口。
            length = round(x[-1])
            (dest.parent/'Offline.mc').write_text(
                'module Offline {\n'+f' const LENGTH={length};\n'+code+'}\n'+
                'module Trial {\n function expected() { return '+str(checks)+'; }\n}\n')
            recorded_points = np.interp(x[-1]*np.arange(4)/4,x,recorded)
            (dest.parent/'trial.json').write_text(json.dumps(dict(
                length_m=length,points=len(route),gpx_remaining_m=recorded_points.tolist())))
        (output/(folder.name+'.json')).write_text(json.dumps(dict(gpx=digest,elevation=elevation)))
    for pct in (0,25,50,75):
        point = x[-1]*pct/100
        a = checks[pct//25] if output else np.interp(point,x,up)
        b = np.interp(point,x,other)
        c = np.interp(point,x,recorded)
        print(f'{pct}% {a:.1f} / {b:.1f} / {c:.1f} 两 DEM 差 {abs(a-b):.1f} m', '符合差值范围' if abs(a-b)<=max(30,b*.1) else '超差')

    if output:
        return [digest,'Copernicus DEM GLO-30 '+folder.name,*np.interp(x[-1]*np.arange(4)/4,x,other)]


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export',type=Path,help='将三份爬坡报告和 DEM 参考值写到新目录')
    out = parser.parse_args().export
    if out:
        out.mkdir(parents=True,exist_ok=False)
    rows = [compare(Path('build')/sample,out) for sample in ('real','long','hk')]
    if out:
        with (out/'ref.csv').open('w',newline='') as file:
            writer = csv.writer(file)
            writer.writerow(Path('docs/ascent-template.csv').read_text().strip().split(','))
            writer.writerows(rows)
