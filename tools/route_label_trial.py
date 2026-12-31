"""同一条西山路线，比较默认标注、优先沿线标注与纯计时字段。"""
import argparse
from pathlib import Path

from bundle import digest,verify_archive
from tools.sim_elevation import with_heights
from tools.west_trial import trajectory

START = 47320
SECONDS = 132


def validate(folder,gpx):
    meta = verify_archive(folder/'FR255-Pro.zip',gpx)
    if ('basemap' in meta or meta['interval_m']!=20 or meta['corridor_m']!=250
            or digest(folder/'field.prg')!=meta['programs']['field.prg']['sha256']
            or digest(folder/meta['beta']['filename'])!=meta['beta']['sha256']):
        raise ValueError('西山走廊程序与存档不符')
    return meta


def playback(new,old,gpx):
    a,b = [validate(p,gpx) for p in (new,old)]
    keys = ('gpx','inputs','layers','points','segments','tiles','elevation','navigation','bounds')
    if (a.get('route_labels') is not True or b.get('route_labels') or any(a[k]!=b[k] for k in keys)
            or a['beta']['signer_sha256']!=b['beta']['signer_sha256']):
        raise ValueError('需要除标注规则以外同源、同一签名的西山走廊包')
    return with_heights(trajectory(gpx,START,SECONDS),a,Path('build/cache'))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('new','old','gpx'):
        parser.add_argument(key,type=Path)
    args = parser.parse_args()
    content = playback(**vars(args))
    with (args.new/'label-run/map.gpx').open('xb') as f:
        f.write(content)
