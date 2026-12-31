"""用香港地政总署 5 米 DTM 复核六条路线的手表爬升资源。"""
import argparse
import csv
import json
import math
import subprocess
from pathlib import Path
from zipfile import BadZipFile, ZipFile
import xml.etree.ElementTree as ET

import numpy as np

from bundle import digest, verify_archive
from climbs import export_climbs, heights, resample
from maps import tracks
from navigation import plan
from prepare import bounds_for, mosaic
from tools.check_ascent import compare
from tools.hill_trials import FIELDS, ORIGIN, fetch

BASE = Path('build/hk-terrain')
LANDSD = 'https://www.landsd.gov.hk/landsd_psi_data/SMO/data/Whole_HK_DTM_5m.zip'
GRID = 'Whole_HK_DTM_5m.asc'


def inputs(folder, offline):
    folder.mkdir(parents=True,exist_ok=True)
    sources = json.loads(Path(__file__).with_suffix('.json').read_text())
    for name,sha in sources.items():
        if name.endswith('.gpx'):
            url = ORIGIN+name
        elif name.endswith('.hgt.gz'):
            url = 'https://s3.amazonaws.com/elevation-tiles-prod/skadi/N22/'+name
        else:
            url = LANDSD
        fetch(folder/name,url,sha,offline)
    return [folder/name for name in sources if name.endswith('.gpx')]


def route_grid(route):
    xs,ys = zip(*route)
    lat = (min(ys)+max(ys))/2
    params = ((min(xs)+max(xs))/2,lat,27830*math.cos(math.radians(lat)),27830)
    _,distances,_ = plan(params,route)
    # 用同一水平路线加密五倍，原有检查点仍在网格上。
    x,lon,lat = resample(route,distances)
    fine = np.linspace(0,x[-1],5*(len(x)-1)+1)
    fine_xy = np.array([np.interp(fine,distances,col) for col in (xs,ys)])
    return distances,lon,lat,fine_xy


def build(path, dest):
    route, = tracks(path)
    z,bounds,_ = mosaic(bounds_for(route,250),path.parent,True)
    tiles = dest/'tiles'
    tiles.mkdir(parents=True,exist_ok=True)
    dem = dest/'map.npz'
    np.savez(dem,z=z,bounds=bounds)
    distances,lon,lat,fine_xy = route_grid(route)
    code = export_climbs(tiles,dem,route,distances)
    packed = [v for row in ET.parse(tiles/'slopes.xml').getroot() for v in json.loads(row.text)]
    checks = [packed[int(q*(len(packed)-1)/4+.5)]//1000 for q in range(4)]
    summary = json.loads((dest/'climbs.json').read_text())
    if checks!=summary['quarter_remaining_m'] or len(packed)!=summary['sample_count']:
        raise ValueError('报告与手表资源不符')
    length = round(distances[-1])
    (dest/'Offline.mc').write_text('module Offline {\n'+f' const LENGTH={length};\n'+code+'}\n'+
                                  'module Trial {\n function expected() { return '+str(checks)+'; }\n}\n')
    report = dict(gpx=digest(path),elevation=summary)
    dest.with_suffix('.json').write_text(json.dumps(report,indent=2)+'\n')
    return report, fine_xy, heights(dem,lon,lat), length


def sample_ascii(stream,east,north):
    """按 ESRI ASCII 栅格的像元中心双线性取样，依次读行，避免常驻整幅 DTM。"""
    header = {}
    for _ in range(6):
        key,value = stream.readline().decode('ascii').split()
        header[key.lower()] = float(value)
    width,height = int(header['ncols']),int(header['nrows'])
    step = header['cellsize']
    if step<=0 or width<2 or height<2:
        raise ValueError('无效地形网格')
    u = (np.asarray(east)-header['xllcorner'])/step-.5
    v = height-.5-(np.asarray(north)-header['yllcorner'])/step
    if u.ndim!=1 or u.shape!=v.shape or not np.all((u>=0)&(u<=width-1)&(v>=0)&(v<=height-1)):
        raise ValueError('位置超出地形网格')
    i,j = np.minimum(u.astype(int),width-2),np.minimum(v.astype(int),height-2)
    dx,dy = u-i,v-j
    order = np.argsort(j)
    offsets = np.searchsorted(j[order],np.arange(height+1))
    out = np.empty(len(u))
    previous = None
    for row in range(height):
        line = stream.readline()
        if not line:
            raise ValueError('地形数据提前结束')
        if offsets[row+1]==offsets[max(0,row-1)]:
            previous = None
            continue
        current = np.fromstring(line,dtype=float,sep=' ')
        if len(current)!=width:
            raise ValueError('地形数据行宽不符')
        if row and offsets[row]>offsets[row-1]:
            k = order[offsets[row-1]:offsets[row]]
            a,b,c = dx[k],dy[k],i[k]
            out[k] = 0
            for values,weight in ((previous[c],(1-a)*(1-b)), (previous[c+1],a*(1-b)),
                                  (current[c],(1-a)*b), (current[c+1],a*b)):
                invalid = (values==header['nodata_value']) | ~np.isfinite(values)
                if np.any(invalid & (weight>0)):
                    raise ValueError('地政总署 DTM 采样缺测')
                out[k] += np.where(invalid,0,values)*weight
        previous = current
    if stream.read().strip():
        raise ValueError('地形数据行数多于声明')
    return out


def reference(z, stride):
    """保持 v0.6 的三角窗物理跨度。加密网格只用于报告敏感性。"""
    if stride not in (1,5) or not np.all(np.isfinite(z)) or len(z)<2:
        raise ValueError('参考剖面无效')
    radius = 3*stride-1
    weights = radius+1-np.abs(np.arange(-radius,radius+1))
    h = np.convolve(np.pad(z,radius,mode='edge'),weights/weights.sum(),'valid')
    h[0],h[-1] = z[0],z[-1]
    remain = np.r_[np.cumsum(np.maximum(0,np.diff(h))[::-1])[::-1],0]
    return np.interp(np.arange(4)*(len(h)-1)/4,np.arange(len(h)),remain).tolist()


def terrain(folder,lon,lat):
    try:
        from pyproj import Transformer
    except ImportError as error:
        raise ValueError('香港地形复核需要额外安装 pyproj==3.7.2') from error
    proj = Transformer.from_crs(4326,2326,always_xy=True,allow_ballpark=False)
    east,north = proj.transform(lon,lat,errcheck=True)
    with ZipFile(folder/'landsd.zip') as archive, archive.open(GRID) as stream:
        return sample_ascii(stream,east,north)


def assess(report,fine,source):
    if len(fine)!=5*(report['elevation']['sample_count']-1)+1:
        raise ValueError('安装包的采样数与路线不符')
    if not np.any(fine):
        raise ValueError('参考网格全部为零，无法核对陆地高程')
    refs = reference(fine[::5],1)
    other = reference(fine,5)
    row = [report['gpx'],source,*refs]
    score = compare(report,dict(zip(FIELDS,row)))
    dense = compare(report,dict(zip(FIELDS,[report['gpx'],source+' dense',*other])))
    return row,dict(dtm_zero_samples=int(np.sum(fine==0)),main=score,dense=dense)


def package_check(folder,archive,gpx,offline):
    # 仅下载地政总署整幅栅格，用户路线和程序留在本机。
    report = verify_archive(archive,gpx)
    route, = tracks(gpx)
    distances,_,_,(lon,lat) = route_grid(route)
    if abs(distances[-1]-report['distance_m'])>.1:
        raise ValueError('安装包里程与路线不符')
    sha = json.loads(Path(__file__).with_suffix('.json').read_text())['landsd.zip']
    folder.mkdir(parents=True,exist_ok=True)
    fetch(folder/'landsd.zip',LANDSD,sha,offline)
    _,result = assess(report,terrain(folder,lon,lat),'LandsD 5m DTM')
    return dict(archive_sha256=digest(archive),dtm_sha256=sha,distance_m=report['distance_m'],**result)


def run(folder, offline):
    out = folder/'results'
    routes = {p.stem:build(p,out/p.stem) for p in inputs(folder,offline)}
    lon,lat = np.hstack([values[1] for values in routes.values()])
    data = terrain(folder,lon,lat)
    rows = [FIELDS]
    results = {}
    start = 0
    for key,(report,xy,h,length) in routes.items():
        fine = data[start:start+xy.shape[1]]
        start += len(fine)
        row,check = assess(report,fine,'LandsD 5m DTM / '+key)
        rows.append(row)
        results[key] = dict(length_m=length,samples=len(h),hills=len(report['elevation']['climbs']),
                            slopes_sha256=digest(out/key/'tiles/slopes.xml'),
                            skadi_minus_dtm_median_m=round(float(np.median(h-fine[::5])),2),
                            **check)
        print(key,length,'米 | 手表',report['elevation']['quarter_remaining_m'],
              '| 地政总署',list(map(round,row[2:])),'| 加密',[round(c['reference_m']) for c in check['dense']['checks']],
              '| 超差',[c['percent'] for c in check['main']['checks'] if not c['within']])
    with (out/'reference.csv').open('w',newline='') as stream:
        csv.writer(stream,lineterminator='\n').writerows(rows)
    (out/'checks.json').write_text(json.dumps(results,indent=2)+'\n')
    return results


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--offline',action='store_true')
    parser.add_argument('--package',type=Path,help='仅复核指定的香港路线安装包')
    parser.add_argument('--gpx',type=Path,help='安装包对应的原始 GPX 路线')
    parser.add_argument('--html',type=Path,help='输出可离线浏览的复核页')
    args = parser.parse_args()
    if bool(args.package)!=bool(args.gpx):
        parser.error('请同时提供 --package 和 --gpx')
    if args.html and args.html.suffix.lower()!='.html':
        parser.error('请使用 .html 扩展名')
    try:
        if args.package:
            result = package_check(BASE,args.package,args.gpx,args.offline)
            results = {'本地安装包':result}
            print(json.dumps(result,ensure_ascii=False,indent=2))
        else:
            results = run(BASE,args.offline)
        if args.html:
            from tools.terrain_report import render
            args.html.write_text(render(results),encoding='utf-8')
    except (ValueError,KeyError,OSError,ET.ParseError,BadZipFile,subprocess.CalledProcessError) as error:
        parser.error(str(error))
    if any(not r['main']['within_all'] or r['main']['low_relief'] for r in results.values()):
        parser.exit(1,'存在超差或低起伏路线，请复核主检查结果。\n')
