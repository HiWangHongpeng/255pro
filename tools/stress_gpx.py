"""将香港 GPX 等索引抽样两遍以加快换块，保留真实坐标。"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import xml.etree.ElementTree as ET


def generate(folder):
    points = ET.parse(folder/'route.gpx').findall('.//{*}trkpt')
    if len(points)!=1717:
        raise ValueError('仅支持香港固定样本')
    root = ET.Element('gpx',version='1.1',creator='FR255Pro',xmlns='http://www.topografix.com/GPX/1/1')
    seg = ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
    start = datetime(2025,1,1,tzinfo=timezone.utc)
    # 交叉和折返样本加入两轮。短距离密集点与跨越多个分块的跳跃相间。
    indices = sorted(set(range(0,len(points),44)) | {1,3,4,437,544,1712,1713,1715,1716})
    for i,k in enumerate(indices*2):
        p = points[k]
        pt = ET.SubElement(seg,'trkpt',lon=p.get('lon'),lat=p.get('lat'))
        ET.SubElement(pt,'ele').text = p.findtext('{*}ele')
        ET.SubElement(pt,'time').text = (start+timedelta(seconds=i)).isoformat().replace('+00:00','Z')
    ET.ElementTree(root).write(folder/'stress.gpx',encoding='utf-8',xml_declaration=True)
    print(len(indices)*2,'个位置')


if __name__=='__main__':
    generate(Path('build/hk'))
