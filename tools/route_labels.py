"""在编译时按路线视野选择等高线数字。手表沿用每图块一个标注的编码。"""
from functools import lru_cache
import heapq
import math

import numpy as np

from climbs import heights


def safe_box(bitmap,col,row,x,y):
    # 由上至下、由左至右绘制。只允许向已画完的上方、左方邻块延伸。
    if not (0<=x<=40 and 0<=y<=50):
        return False
    for a in range((x-22)//64,1):
        for b in range((y-12)//64,1):
            tile = bitmap(col+a,row+b)
            if tile is None:
                return False
            l,r = max(0,x-22-a*64),min(64,x+23-a*64)
            t,d = max(0,y-12-b*64),min(64,y+13-b*64)
            if any(rgb in ((0,255,255),(0,255,0),(255,255,255))
                   for _,rgb in tile.crop((l,t,r,d)).getcolors()):
                return False
    return True


def grid_samples(route,params):
    lon,lat,sx,sy = params
    projected = (np.asarray(route)-[lon,lat])*[sx,-sy]
    distances = np.r_[0,np.cumsum(np.linalg.norm(np.diff(projected,axis=0),axis=1)*(111320/sy))]
    length = distances[-1]
    if not 0<length<=200000:
        raise ValueError('沿线标注需要长度在 0 至 200 公里之间的路线')
    steps = np.r_[np.arange(0,length,10),length]
    # 260 像素表盘，原始倍率。与 TrailMap 的位图原点取整一致。
    x,y = [np.trunc(2-np.interp(steps,distances,v)).astype(int)-130 for v in projected.T]
    return x,y


def score_mask(x,y):
    return (np.abs(x)<=92)&(y>=-42)&(y<=20)&((np.abs(x)>=32)|(np.abs(y)>=20))


def select(options):
    # 优先选择能覆盖最多尚未标注位置的等高线。收益只会减少，出队时再查一次。
    heap = [(-mask.bit_count(),quality,key,mask) for key,quality,mask in options]
    heapq.heapify(heap)
    selected = {}
    covered = 0
    while heap:
        previous,quality,key,mask = heapq.heappop(heap)
        i,j,u,v,h = key
        if (i,j) in selected:
            continue
        fresh = (mask & ~covered).bit_count()
        if fresh==0:
            if previous==0:
                break
            continue
        if -fresh!=previous:
            heapq.heappush(heap,(-fresh,quality,key,mask))
            continue
        if conflict(selected,i,j,u,v):
            continue
        covered |= mask
        selected[i,j] = (u,v,h)
    return selected


def conflict(placed,i,j,u,v):
    for a in range(i-1,i+2):
        for b in range(j-1,j+2):
            if (a,b) in placed:
                x,y,_ = placed[a,b]
                if abs((i-a)*64+u-x)<60 and abs((j-b)*64+v-y)<36:
                    return True
    return False


def prioritize(tiles,candidates,params,route,dem):
    from maps import raster
    lon,lat,sx,sy = params
    x,y = grid_samples(route,params)

    @lru_cache(maxsize=64)
    def image(i,j):
        return raster(tiles,i,j) if (i,j) in tiles else None

    with np.load(dem) as data:
        west,south,east,north = data['bounds']
    initial = []
    for (i,j),items in sorted(candidates.items()):
        for score,u,v,h in sorted(set(items)):
            # 图块边缘的线段中点取整后可能落在 DEM 外。
            if (west<=lon+(64*i+u-128)/sx<=east and south<=lat-(64*j+v-128)/sy<=north
                    and safe_box(image,i,j,u,v)):
                initial.append((i,j,u,v,h,score))
    if not initial:
        return
    i,j,u,v,_,_ = np.array(initial).T
    z = heights(dem,lon+(64*i+u-128)/sx,lat-(64*j+v-128)/sy)
    choices = []
    spare = {}
    for (i,j,u,v,h,score),height in zip(initial,z,strict=True):
        error = abs(h-height)
        if not math.isfinite(error) or error>6:
            continue
        key = (i,j,u,v,h)
        # 同等覆盖优先较平直且与原始高程相符的位置。
        quality = (-score,round(error,4))
        mask = score_mask(x+i*64+u,y+j*64+v)
        if mask.any():
            choices.append((key,quality,int.from_bytes(np.packbits(mask).tobytes(),'big')))
        if u>=23 and v>=13:
            spare.setdefault((i,j),[]).append((quality,u,v,h))
    placed = select(choices)
    # 余下空间沿用疏排，给偏离路线或独立应用平移时看图保留标注。
    for (i,j),items in spare.items():
        if (i,j) in placed:
            continue
        for _,u,v,h in sorted(items):
            if not conflict(placed,i,j,u,v):
                placed[i,j] = (u,v,h)
                break
    tiles.labels.update(placed)
