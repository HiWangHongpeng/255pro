"""小区域 WGS84 等间距 DEM，西南角和东北角均为采样点。"""
import numpy as np
import contourpy


def contour_levels(path, interval):
    with np.load(path, allow_pickle=False) as data:
        z = data["z"]
        west, south, east, north = data["bounds"]
    if not (west < east and south < north and interval > 0):
        raise ValueError("检查 DEM 边界和等高距")
    rows, cols = z.shape
    generator = contourpy.contour_generator(
        x=np.linspace(west, east, cols), y=np.linspace(north, south, rows), z=z)
    low = np.ceil(np.nanmin(z) / interval) * interval
    for level in np.arange(low, np.nanmax(z), interval):
        for line in generator.lines(level):
            yield float(level), line.tolist()


def contours(path, interval):
    for _,line in contour_levels(path,interval):
        yield line


if __name__ == "__main__":
    y, x = np.mgrid[-1:1:81j, -1:1:81j]
    hill = 180*np.exp(-4*((x+.23)**2+(y-.12)**2)) + 45*x
    np.savez("build/demo.npz", z=hill, bounds=[119.99, 29.99, 120.01, 30.01])
