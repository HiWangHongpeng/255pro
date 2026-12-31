"""对 Mojstrovka 样本做两个 DEM 与 GPX 海拔的三方核对。"""
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np
from PIL import Image


def interpolate(z, x, y):
    if not ((x>=0) & (y>=0) & (x<z.shape[1]-1) & (y<z.shape[0]-1)).all():
        raise ValueError('采样超出 DEM')
    i, j = x.astype(int), y.astype(int)
    dx, dy = x-i, y-j
    return ((1-dy)*((1-dx)*z[j,i]+dx*z[j,i+1]) +
            dy*((1-dx)*z[j+1,i]+dx*z[j+1,i+1]))


def main():
    folder = Path('build/real')
    points = ET.parse(folder/'route.gpx').findall('.//{*}trkpt')
    lon, lat, ele = np.array([(float(p.get('lon')), float(p.get('lat')), float(p.find('{*}ele').text))
                              for p in points]).T
    with np.load(folder/'map.npz') as data:
        w, s, e, n = data['bounds']
        z = data['z']
        first = interpolate(z, (lon-w)/(e-w)*(z.shape[1]-1), (n-lat)/(n-s)*(z.shape[0]-1))
    with Image.open(folder/'cop.tif') as image:
        dx, dy, _ = image.tag_v2[33550]
        _, _, _, west, north, _ = image.tag_v2[33922]
        second = interpolate(np.asarray(image), (lon-west)/dx, (north-lat)/dy)
    for label, diff in [('Skadi-GPX', first-ele), ('Copernicus-GPX', second-ele),
                        ('Skadi-Copernicus', first-second)]:
        if not np.isfinite(diff).all():
            raise ValueError('存在缺测点')
        print(label, '绝对差 P50/P95 (m)', np.percentile(abs(diff), [50,95]))


if __name__ == '__main__':
    main()
