"""北京全市图百米线标注、原版和纯计时字段的同轨迹模拟对照。"""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from bundle import digest
from tools.west_trial import trajectory
from tools.sim_elevation import with_heights

SECONDS = 132
START = 36650
SLOTS = ('control','plain','map')


def read(path):
    return json.loads(path.read_text())


def programs(city,plain):
    info = read(city/'report.json')
    original = read(plain/'report.json')
    if (info['labels']['base']!=original['resource_sha256'] or info['dem']!=original['dem']
            or digest(city/'labels.json')!=info['labels']['index']):
        raise ValueError('两组底图来源或标注索引不匹配')
    return compare_programs(city,plain)


def compare_programs(city,plain):
    import libarchive
    programs = {}
    for slot,path in [('plain',plain),('map',city)]:
        package = path/'FR255-Pro-BJ-Beta.iq'
        with libarchive.file_reader(str(package)) as archive:
            prg, = [b''.join(e.get_blocks()) for e in archive if e.pathname.endswith('.prg')]
        out = path/'field.prg'
        if not out.exists():
            with out.open('xb') as f:
                f.write(prg)
        if digest(out)!=sha256(prg).hexdigest():
            raise ValueError('回放程序与 IQ 包不一致')
        programs[slot] = dict(prg=digest(out),iq=digest(package),bytes=package.stat().st_size,
                              prg_bytes=len(prg))
    if programs['plain']['prg']==programs['map']['prg']:
        raise ValueError('两组程序相同')
    return programs


def playback(city,gpx):
    data = read(city/'report.json')
    return with_heights(trajectory(gpx,START,SECONDS),dict(inputs=data['dem']['tiles']),Path('build/cache'))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('city','plain','gpx'):
        parser.add_argument(name,type=Path)
    args = parser.parse_args()
    programs(args.city,args.plain)
    with (args.city/'label-run/map.gpx').open('xb') as f:
        f.write(playback(args.city,args.gpx))
