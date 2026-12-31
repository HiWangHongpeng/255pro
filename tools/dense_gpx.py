"""保留香港样本的全部原始顶点，按线段长度插入额外点模拟十小时逐秒 GPX。"""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from tools.nav_trials import geometry


def densify(data, seconds):
    if seconds<len(data)-1 or len(data)<2:
        raise ValueError('点数不足以保留所有原始顶点')
    lengths = np.linalg.norm(np.diff(geometry(data[:,:2]),axis=0),axis=1)
    if lengths.sum()<=0:
        raise ValueError('路线没有长度')
    # 每段先分配一秒，剩余秒数按累计里程分配，确保首尾和每个原始点均被保留。
    extra = seconds-len(lengths)
    indices = np.arange(len(data))+np.rint(np.r_[0,np.cumsum(lengths)]/lengths.sum()*extra).astype(int)
    return np.stack([np.interp(np.arange(seconds+1),indices,col) for col in data.T],axis=1)


def generate(folder):
    path = folder/'route.gpx'
    if sha256(path.read_bytes()).hexdigest()!='a668f55a2fa09d29874fcf240446669654ebf19829b794fc550fa29d4c2158b1':
        raise ValueError('请先运行 make hk 获取固定香港路线')
    points = ET.parse(path).findall('.//{*}trkpt')
    data = np.array([(float(p.get('lon')),float(p.get('lat')),float(p.findtext('{*}ele'))) for p in points])
    start = datetime(2025,1,1,tzinfo=timezone.utc)
    root = ET.Element('gpx',version='1.1',creator='FR255Pro interpolation',
                      xmlns='http://www.topografix.com/GPX/1/1')
    line = ET.SubElement(ET.SubElement(root,'trk'),'trkseg')
    for i,(lon,lat,z) in enumerate(densify(data,36000)):
        pt = ET.SubElement(line,'trkpt',lon=f'{lon:.10f}',lat=f'{lat:.10f}')
        ET.SubElement(pt,'ele').text = f'{z:.2f}'
        ET.SubElement(pt,'time').text = (start+timedelta(seconds=i)).isoformat().replace('+00:00','Z')
    out = folder/'dense.gpx'
    ET.ElementTree(root).write(out,encoding='utf-8',xml_declaration=True)
    return out


if __name__=='__main__':
    print(generate(Path('build/hk')))
