"""将香港路线从 44.763 公里起等里程重采样，供模拟器复测。"""
import argparse
from datetime import datetime, timedelta, timezone
import math
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np


def generate(folder,mile=False):
    points = ET.parse(folder/'route.gpx').findall('.//{*}trkpt')
    if len(points)!=1717:
        raise ValueError('请使用 make hk 固定样本')
    data = np.array([(float(p.get('lon')),float(p.get('lat')),float(p.findtext('{*}ele'))) for p in points])
    lat = (min(data[:,1])+max(data[:,1]))/2
    scale = np.array([111320*math.cos(math.radians(lat)),111320])
    dist = np.r_[0,np.cumsum(np.linalg.norm(np.diff(data[:,:2],axis=0)*scale,axis=1))]
    steps = np.arange(44763,46764,5) if mile else np.arange(44763,46114,3)
    if dist[-1]<steps[-1]:
        raise ValueError('路线过短')
    path = np.array([np.interp(steps,dist,col) for col in data.T]).T
    root = ET.Element('gpx',version='1.1',creator='FR255Pro',xmlns='http://www.topografix.com/GPX/1/1')
    segment = ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
    start = datetime(2025,1,1,tzinfo=timezone.utc)
    for i,(x,y,z) in enumerate(path):
        point = ET.SubElement(segment,'trkpt',lon=str(x),lat=str(y))
        ET.SubElement(point,'ele').text = str(z)
        ET.SubElement(point,'time').text = (start+timedelta(seconds=i)).isoformat().replace('+00:00','Z')
    ET.ElementTree(root).write(folder/('mile.gpx' if mile else 'pace.gpx'),encoding='utf-8',xml_declaration=True)
    return path


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mile',action='store_true',help='生成 2 公里、5 m/s 的英里自动分圈样本')
    args = parser.parse_args()
    print(len(generate(Path('build/hk'),args.mile)),'个位置')
