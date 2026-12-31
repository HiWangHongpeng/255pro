"""从单个未压缩 SRTM HGT 文件截取矩形，坐标顺序为西、南、东、北。"""
import argparse
import math
import re
from pathlib import Path
import numpy as np


def crop(path, bounds):
    match = re.fullmatch(r'([NS])(\d{2})([EW])(\d{3})', path.stem.upper())
    if not match:
        raise ValueError("文件名应类似 N30E120.hgt")
    ns, lat, ew, lon = match.groups()
    x = int(lon) * (1 if ew == 'E' else -1)
    y = int(lat) * (1 if ns == 'N' else -1)
    west, south, east, north = bounds
    if not (x <= west < east <= x+1 and y <= south < north <= y+1):
        raise ValueError("范围必须在单个 HGT 内")
    grid = np.memmap(path, dtype='>i2', mode='r')
    n = math.isqrt(grid.size)
    if n not in (1201, 3601) or n*n != grid.size:
        raise ValueError("仅支持 1201 或 3601 方阵")
    step = n-1
    left, right = math.floor((west-x)*step), math.ceil((east-x)*step)
    top, bottom = math.floor((y+1-north)*step), math.ceil((y+1-south)*step)
    z = grid.reshape(n, n)[top:bottom+1, left:right+1].astype(float)
    z[z == -32768] = np.nan
    if np.isnan(z).all():
        raise ValueError("所选范围全部缺测")
    return z, [x+left/step, y+1-bottom/step, x+right/step, y+1-top/step]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', type=Path)
    parser.add_argument('bounds', type=float, nargs=4)
    parser.add_argument('out')
    args = parser.parse_args()
    z, bounds = crop(args.path, args.bounds)
    np.savez(args.out, z=z, bounds=bounds)
