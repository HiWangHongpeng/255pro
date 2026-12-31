"""用四条未参与调参的山地 GPX 交叉检查分页资源及两种参考剖面。"""
import argparse
import csv
import gzip
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from bundle import digest
from hgt import crop
from maps import tracks
from tools.check_ascent import compare as score
from tools.compare_climbs import compare

BASE = Path('build/holdout')
ORIGIN = 'https://raw.githubusercontent.com/rizafu/TrailArc/22f7297b574e105bdf51a3f42718a1aac054b7ef/public/gpx/'
FIELDS = ['gpx_sha256','reference']+[f'remaining_{p}_m' for p in (0,25,50,75)]


def fetch(path,url,expected,offline):
    if not path.exists():
        if offline:
            raise ValueError(f'缓存缺失 {path}')
        with TemporaryDirectory(dir=path.parent) as temp:
            item = Path(temp)/'download'
            subprocess.run(['curl','-fsSL','--retry','2','--max-time','180',url,'-o',item],check=True)
            if digest(item)!=expected:
                raise ValueError(f'下载数据与固定样本不一致 {path}')
            item.replace(path)
    if digest(path)!=expected:
        raise ValueError(f'缓存校验失败 {path}')


def prepare(folder,row,offline):
    folder.mkdir(parents=True,exist_ok=True)
    tile = row['tile']
    name = f'Copernicus_DSM_COG_10_{tile[:3]}_00_{tile[3:]}_00_DEM'
    urls = {'route.gpx':ORIGIN+row['route'],
            'tile.gz':f'https://s3.amazonaws.com/elevation-tiles-prod/skadi/{tile[:3]}/{tile}.hgt.gz',
            'cop.tif':f'https://copernicus-dem-30m.s3.amazonaws.com/{name}/{name}.tif'}
    for filename,url in urls.items():
        fetch(folder/filename,url,row['sha256'][filename],offline)
    route = np.array(next(tracks(folder/'route.gpx')))
    with TemporaryDirectory(dir=folder) as tmp:
        raw = Path(tmp)/(tile+'.hgt')
        with gzip.open(folder/'tile.gz') as src,raw.open('wb') as dest:
            shutil.copyfileobj(src,dest)
        z,bounds = crop(raw,(*(route.min(0)-.006),*(route.max(0)+.006)))
    np.savez(folder/'map.npz',z=z,bounds=bounds)


def run(offline):
    samples = json.loads(Path(__file__).with_name('hill_samples.json').read_text())
    out = BASE/'results'
    results = {}
    references = []
    for name,row in samples.items():
        folder = BASE/name
        prepare(folder,row,offline)
        values = compare(folder,out,trial=True)
        references.append(values)
        report = json.loads((out/(name+'.json')).read_text())
        meta = json.loads((out/name/'trial.json').read_text())
        gpx = [values[0],'GPX '+name,*meta['gpx_remaining_m']]
        elevation = report['elevation']
        results[name] = dict(length_m=meta['length_m'],points=meta['points'],
                             hills=len(elevation['climbs']),samples=elevation['sample_count'],
                             copernicus=score(report,dict(zip(FIELDS,values))),
                             gpx_profile=score(report,dict(zip(FIELDS,gpx))))
    with (out/'reference.csv').open('w',newline='') as stream:
        csv.writer(stream,lineterminator='\n').writerows([FIELDS,*references])
    (out/'checks.json').write_text(json.dumps(results,indent=2)+'\n')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--offline',action='store_true')
    run(parser.parse_args().offline)
