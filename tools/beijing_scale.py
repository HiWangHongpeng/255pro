"""用已归档的 18 对模拟器截图，生成 13 MB 与 83 MB 两版的离线比较。"""
from base64 import b64encode
import json
from pathlib import Path

from PIL import Image

from bundle import PROJECT
from tools.beijing_trial import SITES

ROOT=PROJECT/'docs/measurements/beijing'


def read(path):
    return json.loads(path.read_text())


def build(out):
    detail=read(ROOT/'full/detail.json')
    pairs=[]
    for folder,mpp,step in [('standard',12,40),('relief/city',4,20)]:
        path=ROOT/folder
        meta=read(path/'report.json')
        trial=read(path/'trial.json')
        if (meta['pbf']!=detail['pbf'] or meta['mpp']!=mpp or meta['dem']['interval_m']!=step
                or len(trial['sites'])!=len(SITES)):
            raise ValueError('北京对照数据不一致')
        shots=[]
        for i,((name,*_),site) in enumerate(zip(SITES,trial['sites'],strict=True)):
            file=path/f'bj-{i:02d}.png'
            with Image.open(file) as image:
                if (site['name']!=name or site['match']<.9 or not site['red'] or
                        image.size!=(260,260) or image.convert('RGB').getpixel((130,130))!=(255,0,0)):
                    raise ValueError('模拟器截图或对应位置不一致')
            shots.append('data:image/png;base64,'+b64encode(file.read_bytes()).decode())
        pairs.append(dict(iq=trial['iq'],memory=trial['memory']['max_displayed_kB'],images=shots))
    page=Path(__file__).with_suffix('.html').read_text()
    config=dict(sites=SITES,versions=pairs,counts=detail['counts'])
    out.write_text(page.replace('/*DATA*/',json.dumps(config,ensure_ascii=False)),encoding='utf-8')


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    build(parser.parse_args().out)
