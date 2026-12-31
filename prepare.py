"""按 GPX 范围缓存 Skadi 与 OSM，生成走廊地图，可选构建两种 PRG。"""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

import numpy as np
from hgt import crop
from maps import compile_map, export, tracks



def bounds_for(route, corridor):
    if len(route)<2 or not 0 < corridor <= 2000:
        raise ValueError("需要至少两个轨迹点，单侧宽度在 0 至 2000 米之间")
    if not all(-180 <= x <= 180 and -80 <= y <= 80 for x,y in route):
        raise ValueError("不支持的经纬度")
    xs, ys = zip(*route)
    margin = (corridor*1.02+300)/111320
    dx = margin/math.cos(math.radians(max(map(abs,ys))))
    west, south = math.floor((min(xs)-dx)*1000)/1000, math.floor((min(ys)-margin)*1000)/1000
    east, north = math.ceil((max(xs)+dx)*1000)/1000, math.ceil((max(ys)+margin)*1000)/1000
    if west < -180 or east > 180 or (east-west)*(north-south)>.08:
        raise ValueError("自动下载范围过大或跨日期线，请分段或使用本地数据")
    return west, south, east, north


def tile_id(x,y):
    return f'{"N" if y>=0 else "S"}{abs(y):02d}{"E" if x>=0 else "W"}{abs(x):03d}'


def fetch(path, url, offline, query=None):
    if path.is_file() and path.stat().st_size:
        return
    if offline:
        raise ValueError(f"本地缓存缺少 {path.name}")
    args = ['curl','-fsSL','--retry','2','--max-time','150','-A','FR255Pro/0.4 offline maps']
    if query:
        args += ['-G','--data-urlencode','data='+query]
    with TemporaryDirectory(dir=path.parent) as tmp:
        temp = Path(tmp)/'response'
        subprocess.run(args+[url,'-o',str(temp)],check=True)
        if query:
            root = ET.parse(temp).getroot()
            if root.tag!='osm' or root.find('remark') is not None or root.find('way') is None:
                raise ValueError("未获得完整 OSM 道路，请缩小范围或使用本地数据")
        else:
            with gzip.open(temp) as stream:
                if len(stream.read(3601*3601*2+1)) not in (1201*1201*2,3601*3601*2):
                    raise ValueError("高程瓦片长度无效")
        temp.replace(path)


def mosaic(bounds, cache, offline):
    west,south,east,north = bounds
    rows, files = [], []
    resolution = None
    for y in reversed(range(math.floor(south), math.ceil(north))):
        cols = []
        for x in range(math.floor(west), math.ceil(east)):
            name = tile_id(x,y)
            path = cache/(name+'.hgt.gz')
            fetch(path, f'https://s3.amazonaws.com/elevation-tiles-prod/skadi/{name[:3]}/{path.name}', offline)
            files.append(path)
            with TemporaryDirectory(dir=cache) as temp:
                raw = Path(temp)/(name+'.hgt')
                with gzip.open(path) as src, raw.open('wb') as out:
                    shutil.copyfileobj(src,out)
                if resolution is not None and raw.stat().st_size != resolution:
                    raise ValueError("相邻 DEM 分辨率不同，请先重采样")
                resolution = raw.stat().st_size
                z, box = crop(raw, (max(west,x),max(south,y),min(east,x+1),min(north,y+1)))
            if not cols and not rows:
                left, top = box[0], box[3]
            # 相邻 HGT 共用一行或一列边界采样，拼接时只保留一份。
            cols.append(z[:,1:] if cols else z)
        row = np.hstack(cols)
        rows.append(row[1:] if rows else row)
    return np.vstack(rows), [left,box[1],box[2],top], files


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(gpx, corridor, offline, build):
    routes = list(tracks(gpx))
    if len(routes)!=1:
        raise ValueError("自动打包需要一个连续轨迹段，不会跨断点连线")
    route = routes[0]
    bounds = bounds_for(route,corridor)
    w,s,e,n = bounds
    cache = Path('build/cache')
    cache.mkdir(parents=True,exist_ok=True)
    z, area, files = mosaic(bounds,cache,offline)
    query = f'[out:xml][timeout:60];way[highway]({s},{w},{n},{e});out body qt;>;out skel qt;'
    osm = cache/(hashlib.sha256(query.encode()).hexdigest()[:20]+'.osm')
    fetch(osm,'https://overpass-api.de/api/interpreter',offline,query)
    root = Path('build/packages' if build else 'build/maps')
    root.mkdir(parents=True,exist_ok=True)
    # 构建失败时清理本次临时文件，保留之前已验证的安装包。
    with TemporaryDirectory(dir=root) as tmp:
        dest = Path(tmp)/'output'
        dest.mkdir()
        report = write_package(dest,gpx,corridor,build,route,bounds,files,osm,z,area)
        final = root/f'{digest(gpx)[:16]}-{corridor}-{Path(tmp).name}'
        dest.rename(final)
    print(final,report['programs'])
    return final


def write_package(dest,gpx,corridor,build,route,bounds,files,osm,z,area):
    dem = dest/'dem.npz'
    np.savez(dem,z=z,bounds=area)
    params,tiles = compile_map(gpx,dem,osm,40,4,1,corridor)
    export(params,tiles,route,dem)
    report = dict(gpx=digest(gpx),bounds=bounds,corridor_m=corridor,scale_m=4,interval_m=40,
                  points=len(route),tiles=len(tiles),segments=sum(map(len,tiles.values())),
                  inputs={p.name:digest(p) for p in files+[osm]},programs={})
    sx,sy = params[2:]
    report['distance_m'] = round(sum(math.hypot((x-u)*sx,(y-v)*sy)*4
                                     for (x,y),(u,v) in zip(route,route[1:])),1)
    report["elevation"] = json.loads(Path("build/climbs.json").read_text())
    report['max_segments_per_tile'] = max(map(len,tiles.values()))
    report['layers'] = {name:sum((line>>28)==kind for tile in tiles.values() for line in tile)
                        for kind,name in enumerate(('contour','road','trail','route'))}
    shutil.copyfile('build/preview.png',dest/'preview.png')
    if build:
        # 构建所用输入路径固定在工作区内，避免把外部文件名插入 Make 命令。
        local = dest/'route.gpx'
        if gpx.resolve()!=local.resolve():
            shutil.copyfile(gpx,local)
        subprocess.run(['bash','tools/cloud-build.sh',f'GPX={local}',f'DEM={dem}',f'OSM={osm}',
                        f'CORRIDOR={corridor}','SCALE=4','INTERVAL=40','TOLERANCE=1'],check=True)
        for name in ['field.prg','app.prg']:
            output = dest/name
            shutil.copyfile(Path('build')/name,output)
            report['programs'][name] = dict(bytes=output.stat().st_size,sha256=digest(output))
    (dest/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('gpx',type=Path)
    parser.add_argument('--corridor',type=int,default=250)
    parser.add_argument('--offline',action='store_true')
    parser.add_argument('--build',action='store_true')
    args = parser.parse_args()
    prepare(**vars(args))
