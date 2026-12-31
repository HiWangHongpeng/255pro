"""为模拟回放生成含 Skadi 海拔的 GPX。输入必须是不含海拔的测试轨迹。"""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

import numpy as np

from bundle import digest
from climbs import heights
from prepare import mosaic

NS='http://www.topografix.com/GPX/1/1'


def with_heights(raw,meta,cache):
    root=ET.fromstring(raw)
    pts=root.findall('./{*}trk/{*}trkseg/{*}trkpt')
    if (root.tag!='{'+NS+'}gpx' or root.get('creator')!='FR255 Pro simulator'
            or len(root.findall('.//{*}trkseg'))!=1 or len(pts)<2
            or any(len(p)!=1 or p[0].tag!='{'+NS+'}time' for p in pts)):
        raise ValueError('仅适用于一段没有高程的模拟器回放')
    xy=np.array([(float(p.get('lon')),float(p.get('lat'))) for p in pts])
    if not np.isfinite(xy).all() or (np.abs(xy)>[180,90]).any():
        raise ValueError('回放坐标无效')
    # 进线路段可能在 GPX 走廊外。按实际回放取高程，检查每块来源与制图一致。
    bounds=[*(xy.min(axis=0)-.001),*(xy.max(axis=0)+.001)]
    if np.max(np.ptp(xy,axis=0))>2:
        raise ValueError('回放范围过大')
    z,box,files=mosaic(bounds,cache,True)
    if any(meta['inputs'].get(p.name)!=digest(p) for p in files):
        raise ValueError('回放高程来源与制图清单不符')
    if not np.isfinite(z).all() or (z==-32768).any():
        raise ValueError('回放区域缺少高程')
    with TemporaryDirectory() as d:
        dem=Path(d)/'area.npz'
        np.savez(dem,z=z,bounds=box)
        values=heights(dem,*xy.T)
    for point,h in zip(pts,values,strict=True):
        ele=ET.Element('{'+NS+'}ele')
        ele.text=f'{h:.2f}'
        point.insert(0,ele)
    ET.register_namespace('',NS)
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('input','manifest','output'):
        p.add_argument(key,type=Path)
    p.add_argument('--cache',type=Path,default=Path('build/cache'))
    args=p.parse_args()
    data=with_heights(args.input.read_bytes(),json.loads(args.manifest.read_text()),args.cache)
    with args.output.open('xb') as dest:
        dest.write(data)
