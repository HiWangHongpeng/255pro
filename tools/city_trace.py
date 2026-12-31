"""为西山固定测试制作带时钟日志的局部模拟器字段。不得用作个人安装包。"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

from bundle import PROJECT,digest
from maps import compile_map,export,tracks
from tools.beijing import Grid
from tools.beijing_resources import module,check
from tools.combined_build import compatible,coverage,configure


def prepare(folder,base,dest):
    meta=json.loads((PROJECT/'docs/measurements/beijing/west51/city.json').read_text())
    info=json.loads((base/'report.json').read_text())
    compatible(info,meta)
    if check(base,info)!=meta['basemap']['resource_sha256']:
        raise ValueError('底图版本不符')
    keys=coverage(base,meta['bounds'])
    gpx,dem,osm=[folder/k for k in ('west.gpx','dem.npz','beijing-route.osm')]
    if digest(gpx)!=meta['gpx'] or digest(osm)!=meta['inputs'][osm.name]:
        raise ValueError('只接受固定的西山样本')
    dest.mkdir(parents=True,exist_ok=False)
    for name in ('resources','source','field'):
        shutil.copytree(PROJECT/name,dest/name)
    shutil.copyfile(PROJECT/'field.xml',dest/'field.xml')
    configure(dest,{})
    entry=dest/'field/Entry.mc'
    text=entry.read_text()
    if text.count('new CombinedMap()')!=1:
        raise ValueError('地图入口已变更')
    entry.write_text(text.replace('new CombinedMap()','new CityTrace()'))
    shutil.copyfile(PROJECT/'profile/CityTrace.mc',dest/'field/CityTrace.mc')
    params,tiles=compile_map(gpx,dem,osm,20,4,1,250)
    export(params,tiles,next(tracks(gpx)),dem,dest/'build',overlay=True)
    if json.loads((dest/'build/climbs.json').read_text())!=meta['elevation']:
        raise ValueError('高程版本不符')
    grid=Grid(4)
    out=dest/'base/tiles'
    out.mkdir(parents=True)
    root=ET.Element('drawables')
    for item in ET.parse(base/'tiles/bitmaps.xml').getroot():
        if int(item.get('id')[1:]) in keys:
            root.append(item)
            shutil.copyfile(base/'tiles'/item.get('filename'),out/item.get('filename'))
    ET.ElementTree(root).write(out/'bitmaps.xml')
    (dest/'build/generated/Beijing.mc').write_text(module(grid,grid.cols,grid.rows,grid.side,keys))
    compile_trace(dest)
    print(len(keys),'块北京底图，程序校验值',digest(dest/'trace.prg'))


def compile_trace(dest):
    with TemporaryDirectory() as tmp:
        key=Path(tmp)/'test.der'
        raw=subprocess.check_output(['openssl','genpkey','-algorithm','RSA','-pkeyopt','rsa_keygen_bits:4096',
                        '-outform','PEM'],stderr=subprocess.DEVNULL)
        subprocess.run(['openssl','pkcs8','-topk8','-nocrypt','-outform','DER','-out',str(key)],
                       input=raw,check=True)
        subprocess.run(['monkeyc','-w','-r','-f','field.jungle','-d','fr255','-y',str(key),
                        '-o','trace.prg'],cwd=dest,check=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('folder','base','dest'):
        p.add_argument(name,type=Path)
    prepare(**vars(p.parse_args()))
