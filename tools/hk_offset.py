"""在香港固定样本的第 154 段中点向北模拟一次偏航。索引从零开始。"""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import math
import xml.etree.ElementTree as ET

import numpy as np


folder = Path('build/hk')
points = ET.parse(folder/'route.gpx').findall('.//{*}trkpt')
route = np.array([(float(p.get('lon')),float(p.get('lat'))) for p in points])
scale = np.array([111320*math.cos(math.radians(22.40521)),111320])
xy = (route-route[0])*scale
origin = (xy[154]+xy[155])/2
delta = np.diff(xy,axis=0)
root = ET.Element('gpx',version='1.1',creator='FR255Pro',xmlns='http://www.topografix.com/GPX/1/1')
seg = ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
start = datetime(2025,1,1,tzinfo=timezone.utc)
for j in range(95):
    outside = 12<=j<54
    loc = origin+[j%3,65 if outside else 0]
    a = loc-xy[:-1]
    t = np.clip((a*delta).sum(1)/np.maximum(.01,(delta**2).sum(1)),0,1)
    gap = np.linalg.norm(a-t[:,None]*delta,axis=1).min()
    if (outside and gap<=50) or (not outside and gap>25):
        raise ValueError('偏航测试坐标不符合预定条件')
    x,y = loc/scale+route[0]
    pt = ET.SubElement(seg,'trkpt',lon=str(x),lat=str(y))
    ET.SubElement(pt,'ele').text='100'
    ET.SubElement(pt,'time').text=(start+timedelta(seconds=j)).isoformat().replace('+00:00','Z')
ET.ElementTree(root).write(folder/'offset.gpx',encoding='utf-8',xml_declaration=True)
