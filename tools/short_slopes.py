"""在合成短坡上比较四个位置的剩余爬升，并生成离线模拟器夹具。"""
import argparse
from pathlib import Path

import numpy as np

from climbs import analyze, remaining_gain, smooth


def fixture(dest):
    # 赤道上长 9,999 米的直线路线，使用 401 个点，避免浮点取整多出一格。
    dest.mkdir(parents=True,exist_ok=False)
    dx = 9999/400
    samples = np.arange(-16,417)
    height = 100+10*np.sin(2*np.pi*samples/10)
    height += np.random.default_rng(42).normal(0,2,len(samples))
    np.savez(dest/'map.npz',z=np.tile(height,(3,1)),
             bounds=[-16*dx/111320,-.004,416*dx/111320,.004])
    points = ''.join(f'<trkpt lat="0" lon="{i*dx/111320}"/>' for i in range(401))
    (dest/'route.gpx').write_text('<gpx><trk><trkseg>'+points+'</trkseg></trk></gpx>')
    (dest/'roads.osm').write_text('<osm/>')


def previous(z):
    """冻结 26f15bd 的窗口选择，仅用于此处 10 公里等距合成数据的回归。"""
    base = smooth(z,2)
    if (np.ptp(base)<30 and remaining_gain(base)[0]<remaining_gain(z)[0]*2/3 and
            all(np.quantile(abs(base[n:]-base[:-n]),.9)<10 for n in (4,8))):
        return smooth(z,5)
    return base


def compare(shape,count=100):
    # 采用开发时未使用的相位、路线参数和随机种子。
    x = np.arange(0,10001,25)
    hits = np.zeros(2,dtype=int)
    active = 0
    error = []
    for seed in range(10000,10000+count):
        rng = np.random.default_rng(seed)
        wavelength = rng.uniform(180,350)
        phase = 2*np.pi*x/wavelength+rng.uniform(0,2*np.pi)
        amplitude = rng.uniform(6,11)
        if shape=='vary':
            phase += 1.5*np.sin(2*np.pi*x/900)
        ground = amplitude*np.sin(phase)
        if shape=='triangle':
            ground = amplitude*2/np.pi*np.arcsin(np.sin(phase))
        elif shape=='mixed':
            ground[:200] = 0
        elif shape=='long':
            ground = amplitude*np.sin(phase/5)
        elif shape=='flat':
            ground[:] = 0
        elif shape not in ('sine','vary','correlated'):
            raise ValueError('未知合成路线')
        noise = rng.normal(0,rng.uniform(.5,2.5),len(x))
        if shape=='correlated':
            noise = np.convolve(noise,[1,2,1],mode='same')/np.sqrt(6)
        z = ground+noise
        info = {}
        _,up,_,_ = analyze(x,z,diagnostics=info)
        active += info['filter_mode'] in ('short_slopes','mixed_slopes')
        ref = remaining_gain(ground)[::100][:4]
        estimates = np.rint(np.stack((remaining_gain(previous(z)),up))[:,:400:100])
        delta = abs(estimates-ref)
        error.append(delta)
        hits += np.all(delta<=np.maximum(30,.1*ref),axis=1)
    return dict(samples=count,active=active,all_four=hits.tolist(),
                mae_m=np.mean(error,axis=(0,2)).round(2).tolist())


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixture',type=Path,help='写入新目录，供模拟器使用')
    args = parser.parse_args()
    if args.fixture:
        fixture(args.fixture)
    else:
        for shape in ('sine','vary','triangle','correlated','mixed','long','flat'):
            print(shape,compare(shape))
