"""用 GDAL 复算香港主检查的参考值。仅需系统的 python3-gdal 和 NumPy。"""
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
from osgeo import gdal, osr


def quarter_gains(path, dataset, transform):
    # 独立读取公开 GPX 并计算等距采样点，不导入制图工具。
    coords = np.array([(float(pt.get('lon')), float(pt.get('lat')))
                       for pt in ET.parse(path).findall('.//{*}trkpt')])
    lon, lat = coords.T
    mid = (max(lat) + min(lat)) / 2
    delta = np.diff(coords, axis=0) * [111320 * math.cos(math.radians(mid)), 111320]
    dist = np.r_[0, np.cumsum(np.linalg.norm(delta, axis=1))]
    x = np.linspace(0, dist[-1], math.ceil(dist[-1] / 25) + 1)
    # OSR 采用 EPSG 轴序。4326 为纬、经，2326 为北、东。
    points = list(zip(np.interp(x, dist, lat), np.interp(x, dist, lon)))
    north, east, _ = np.array(transform.TransformPoints(points)).T
    inv = gdal.InvGeoTransform(dataset.GetGeoTransform())
    col, row = np.array([gdal.ApplyGeoTransform(inv, e, n) for e, n in zip(east, north)]).T - .5
    left, top = math.floor(min(col)), math.floor(min(row))
    data = dataset.ReadAsArray(left, top, int(max(col)) - left + 2, int(max(row)) - top + 2)
    nodata = dataset.GetRasterBand(1).GetNoDataValue()
    z = []
    for i, j in zip(col - left, row - top):
        u, v = int(i), int(j)
        dx, dy = i - u, j - v
        patch = data[v:v+2, u:u+2]
        if np.any(patch == nodata):
            raise ValueError(f'{path.name} 采样邻域有缺测值')
        z.append(np.array([1-dy, dy]) @ patch @ [1-dx, dx])
    profile = np.convolve(np.pad(z, 2, mode='edge'), np.array([1, 2, 3, 2, 1])/9, 'valid')
    profile[[0, -1]] = z[0], z[-1]
    gain = np.r_[0, np.cumsum(np.maximum(np.diff(profile), 0))]
    return gain[-1] - np.interp(np.arange(4) * dist[-1] / 4, x, gain)


def main():
    gdal.UseExceptions()
    root = Path('build/hk-terrain')
    archive = (root / 'landsd.zip').resolve()
    dataset = gdal.Open(f'/vsizip/{archive}/Whole_HK_DTM_5m.asc')
    source, target = osr.SpatialReference(), osr.SpatialReference()
    for crs, code in ((source, 4326), (target, 2326)):
        crs.ImportFromEPSG(code)
        crs.SetAxisMappingStrategy(osr.OAMS_AUTHORITY_COMPLIANT)
    transform = osr.CoordinateTransformation(source, target)
    results = json.loads((root / 'results/checks.json').read_text())
    paths = json.loads(Path(__file__).with_name('hk_terrain.json').read_text())
    for name in paths:
        if name.endswith('.gpx'):
            values = quarter_gains(root / name, dataset, transform)
            rows = results[Path(name).stem]['main']['checks']
            if [r['percent'] for r in rows] != [0, 25, 50, 75]:
                raise ValueError(f'{name} 检查位置不符')
            error = np.max(np.abs(values - [r['reference_m'] for r in rows]))
            print(f'{name} 参考值复算最大绝对差 {error:.3g} 米')
            if not error < .001:
                raise ValueError('复算差异达到 1 毫米，请检查坐标转换与网格读取')


if __name__ == '__main__':
    main()
