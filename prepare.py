"""按 GPX 范围缓存 Skadi 与 OSM，生成走廊地图，可选构建两种 PRG。"""
import argparse
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

import numpy as np
from hgt import crop
from maps import compile_map, export, tracks
from bundle import compile_programs, capacity, digest, publish, summary, TARGETS
from tools.check_corridor import check_route
from tools.check_navigation import verify_navigation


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
    args = ['curl','-fsSL','--retry','2','--max-time','150','-A','FR255Pro/0.7 offline maps']
    if query:
        args += ['-G','--data-urlencode','data='+query]
    with TemporaryDirectory(dir=path.parent) as tmp:
        temp = Path(tmp)/'response'
        subprocess.run(args+[url,'-o',str(temp)],check=True)
        if query:
            validate_osm(temp)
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


def validate_osm(path):
    root = ET.parse(path).getroot()
    if root.tag!='osm' or root.find('remark') is not None:
        raise ValueError("OSM 响应不完整，请清除对应缓存后重试")
    nodes = {node.get('id') for node in root.findall('node')}
    roads = root.findall("way/tag[@k='highway']/..")
    if not roads:
        raise ValueError("未获得 OSM 道路，无法核实所需图层")
    for way in roads:
        refs = way.findall('nd')
        if len(refs)<2 or any(ref.get('ref') not in nodes for ref in refs):
            raise ValueError("OSM 道路缺少节点，拒绝生成断线地图")


def prepare(gpx, corridor, offline, build, target='both', free_kib=None, output=None, progress=print, *, beijing=False, beta=False, basemap=None, interval=None, route_labels=False):
    if route_labels and basemap is not None:
        raise ValueError('沿线标注仅支持独立路线包，避免遮盖北京底图的道路和已有标注')
    if interval is not None and (type(interval) is not int or interval not in (20,40)):
        raise ValueError('等高距应为 20 或 40 米')
    if basemap is not None:
        if not beta:
            raise ValueError("合并北京全市底图需选 --beta")
        if not (Path(basemap)/'report.json').is_file() or not (Path(basemap)/'tiles/bitmaps.xml').is_file():
            raise ValueError('请选择含 report.json 和 tiles 的北京四米底图目录')
        from tools.combined_build import interval_for
        base_interval=interval_for(json.loads((Path(basemap)/'report.json').read_text()))
        if interval is not None and interval!=base_interval:
            raise ValueError('指定等高距与北京底图不符，请更换底图或省略 --interval')
        interval=base_interval
        beijing=True
    if beta:
        from tools.route_beta import config
        config()
        if target!="field" or not build:
            raise ValueError("IQ 导出仅支持编译数据字段")
    if target not in TARGETS or (free_kib is not None and (free_kib<0 or not build)):
        raise ValueError('请确认安装类型和可用空间，容量只能在编译时核对')
    progress('正在检查 GPX 轨迹')
    gpx = Path(gpx)
    fingerprint = digest(gpx)
    doc = ET.parse(gpx).getroot()
    segments = [p for p in doc.iter() if p.tag.split('}')[-1] in ('trkseg','rte')]
    if doc.tag.split('}')[-1]!='gpx' or len(segments)!=1:
        raise ValueError("自动打包需要一个连续轨迹段，不会跨断点连线")
    segment = segments[0]
    expected = 'rtept' if segment.tag.split('}')[-1]=='rte' else 'trkpt'
    valid = {p for p in segment if p.tag.split('}')[-1]==expected}
    if any(p not in valid for p in doc.iter() if p.tag.split('}')[-1] in ('trkpt','rtept')):
        raise ValueError('GPX 存在段外或混用的轨迹点，请检查 trkseg 与 trkpt、rte 与 rtept 的对应关系')
    try:
        routes = list(tracks(gpx))
    except (KeyError,ValueError) as exc:
        raise ValueError('轨迹点缺失经纬度或坐标不是数字') from exc
    if len(routes)!=1 or len(set(routes[0]))<2:
        raise ValueError("需要至少两个不同的轨迹点")
    route = routes[0]
    bounds = bounds_for(route,corridor)
    w,s,e,n = bounds
    cache = Path('build/cache')
    cache.mkdir(parents=True,exist_ok=True)
    progress('正在读取高程瓦片')
    z, area, files = mosaic(bounds,cache,offline)
    query = f'[out:xml][timeout:60];way[highway]({s},{w},{n},{e});out body qt;>;out skel qt;'
    osm = cache/(hashlib.sha256(query.encode()).hexdigest()[:20]+'.osm')
    progress('正在读取 OSM 路网')
    if not beijing:
        fetch(osm,'https://overpass-api.de/api/interpreter',offline,query)
        validate_osm(osm)
    root = Path(output) if output else Path('build/packages' if build else 'build/maps')
    root.mkdir(parents=True,exist_ok=True)
    # 构建失败时清理本次临时文件，保留之前已验证的安装包。
    with TemporaryDirectory(dir=root) as tmp:
        dest = Path(tmp)/'output'
        dest.mkdir()
        regional=None
        if beijing:
            from tools.beijing_route import extract
            osm=Path(tmp)/'beijing-route.osm'
            regional=extract(bounds,osm,offline)
            validate_osm(osm)
        progress('正在生成地图并检查路线覆盖')
        local = Path(tmp)/'route.gpx'
        shutil.copyfile(gpx,local)
        if digest(local)!=fingerprint:
            raise ValueError('GPX 在处理过程中已更改，请重试')
        report = write_package(dest,local,corridor,build,route,bounds,files,osm,z,area,target,free_kib,progress,regional=regional,beta=beta,basemap=basemap,interval=interval or 40,route_labels=route_labels)
        final = root/f'FR255-{fingerprint[:8]}-{corridor}m-{Path(tmp).name[3:]}'
        dest.rename(final)
    progress('生成完成')
    return final


def gpx_profile(gpx,route,params,estimates):
    """与轨迹自带海拔交叉检查。缺点不插补，也不改写手表爬坡数据。"""
    from climbs import resample, remaining_gain, smooth

    points = [p for segment in ET.parse(gpx).iter()
              if segment.tag.split('}')[-1] in ('trkseg','rte')
              for p in segment if p.tag.split('}')[-1] in ('trkpt','rtept')]
    try:
        z = np.array([float(p.findtext('{*}ele')) for p in points])
    except (ValueError,TypeError):
        return dict(status='incomplete')
    if len(z)!=len(route) or not np.isfinite(z).all() or z.min()<-500 or z.max()>9000:
        return dict(status='invalid')
    if np.ptp(z)==0:
        return dict(status='constant')
    scale = np.array(params[2:])*(111320/params[3])
    distances = np.r_[0,np.cumsum(np.linalg.norm(np.diff(route,axis=0)*scale,axis=1))]
    x,_,_ = resample(route,distances)
    profile = smooth(np.interp(x,distances,z),2)
    refs = np.interp(x[-1]*np.arange(4)/4,x,remaining_gain(profile))
    mismatches = [25*i for i,(estimate,ref) in enumerate(zip(estimates,refs))
                  if abs(estimate-ref)>max(30,ref*.1)]
    return dict(status='different' if mismatches else 'within',
                quarter_remaining_m=refs.round(2).tolist(),outside_percent=mismatches)


def write_package(dest,gpx,corridor,build,route,bounds,files,osm,z,area,target,free_kib,progress,*,regional=None,beta=False,basemap=None,interval=40,route_labels=False):
    work = dest.parent
    dem = work/'dem.npz'
    np.savez(dem,z=z,bounds=area)
    params,tiles = compile_map(gpx,dem,osm,interval,4,1,corridor,route_labels=route_labels)
    generated = work/'build'
    retained = export(params,tiles,route,dem,generated)
    navigation = verify_navigation(generated,params,route,len(retained))
    coverage = check_route(generated,route,corridor,dem=dem,osm=osm,route_labels=route_labels)
    report = dict(device="fr255",coverage=coverage,dem_missing=0,navigation=navigation,
                  sources=dict(osm='https://overpass-api.de/api/interpreter',
                               dem='https://s3.amazonaws.com/elevation-tiles-prod/skadi/'),
                  gpx=digest(gpx),bounds=bounds,corridor_m=corridor,scale_m=4,interval_m=interval,
                  points=len(route),tiles=len(tiles),contour_labels=len(tiles.labels),segments=sum(map(len,tiles.values())),
                  inputs={p.name:digest(p) for p in files+[osm]},programs={})
    if route_labels:
        report['route_labels'] = True
    if regional:
        from tools.beijing_route import SOURCE
        report['sources']['osm']=SOURCE
        report['inputs'].update(regional)
    sx,sy = params[2:]
    report['distance_m'] = round(sum(math.hypot((x-u)*sx,(y-v)*sy)*4
                                     for (x,y),(u,v) in zip(route,route[1:])),1)
    report["elevation"] = json.loads((generated/"climbs.json").read_text())
    report['gpx_profile'] = gpx_profile(gpx,route,params,report['elevation']['quarter_remaining_m'])
    report['max_segments_per_tile'] = max(map(len,tiles.values()))
    report['layers'] = {name:sum((line>>28)==kind for tile in tiles.values() for line in tile)
                        for kind,name in enumerate(('contour','road','trail','route'))}
    shutil.copyfile(generated/'preview.png',dest/'preview.png')
    if basemap is not None:
        from tools.combined_build import combine
        progress('正在组合北京四米底图和 GPX 路线')
        report['basemap']=combine(Path(basemap),work,report,tiles,params,route,dem)
    if build:
        progress('正在编译 fr255 程序')
        if beta:
            report['beta']={}
            report['programs']=compile_programs(work,dest,target,beta=report['beta'],combined=basemap is not None)
        else:
            report['programs'] = compile_programs(work,dest,target)
        report['signature'] = 'developer' if os.environ.get('CIQ_KEY') else 'temporary'
        report['capacity'] = capacity(report['programs'],free_kib)
    progress('正在写入报告和校验安装包')
    publish(dest,report)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('gpx',type=Path)
    parser.add_argument('--corridor',type=int,default=250,help='单侧米数，默认 250')
    parser.add_argument('--interval',type=int,choices=(20,40),help='等高距，路线包默认 40 米，合并版自动跟随底图')
    parser.add_argument('--route-labels',action='store_true',help='按沿线视野优先放置海拔数字，适用单条路线包')
    parser.add_argument('--offline',action='store_true',help='只读取已下载的数据')
    parser.add_argument('--basemap',type=Path,help='与 --beta 同用，叠加 GPX 到指定北京全市四米构建目录，自动启用 --beijing')
    parser.add_argument('--beijing',action='store_true',help='从北京 Geofabrik 路网裁剪，复用全市地图的下载缓存')
    parser.add_argument('--build',action='store_true',help='编译并生成 ZIP，默认只预览')
    parser.add_argument('--beta',action='store_true',help='生成个人测试 IQ，自动选择 --build --target field，不上传')
    parser.add_argument('--target',choices=TARGETS,help='选择数据字段、独立应用或两者')
    parser.add_argument('--free-kib',type=int,help='手表可用空间，单位 KiB')
    parser.add_argument('--output',type=Path,help='保存结果的父目录')
    args = parser.parse_args()
    if args.beta:
        args.build=True
    if args.target is None:
        args.target='field' if args.beta else 'both'
    try:
        final = prepare(**vars(args))
        print(summary(json.loads((final/'report.json').read_text(encoding='utf-8'))))
        print(final.resolve())
    except (ValueError,KeyError,OSError,EOFError,ET.ParseError,subprocess.CalledProcessError) as exc:
        parser.exit(1,f'生成失败，{exc}\n')
