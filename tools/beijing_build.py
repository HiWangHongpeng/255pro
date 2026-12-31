"""准备北京区域地图数据，在本地使用独立的测试签名导出 IQ 包。"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import uuid
import xml.etree.ElementTree as ET

from prepare import fetch,tile_id
from tools.beijing import DATA,generate
from tools.beijing_resources import check

ROOT = Path(__file__).resolve().parents[1]
BASE = Path('build/beijing')
CACHE = Path('build/cache')
OUTPUTS = {'center':Path('build/bj-center'),'labels':Path('build/bj-labels'),'relief':Path('build/bj-relief'),'full':Path('build/bj-full'),'standard':Path('build/bj'),'lite':Path('build/bj-small'),'hd':Path('build/bj-hd')}


def download_osm():
    BASE.mkdir(parents=True,exist_ok=True)
    CACHE.mkdir(parents=True,exist_ok=True)
    for suffix,filename in [('-latest.osm.pbf','beijing.osm.pbf'),('.poly','beijing.poly')]:
        out = BASE/filename
        if out.is_file() and out.stat().st_size:
            continue
        with TemporaryDirectory(dir=BASE) as temp:
            target = Path(temp)/filename
            subprocess.run(['curl','-fsSL','--retry','2','--max-time','300','-o',str(target),DATA+suffix],check=True)
            if filename.endswith('pbf'):
                import osmium
                with osmium.io.Reader(str(target)) as reader:
                    if not reader.header().box().valid():
                        raise ValueError('OSM 提取文件缺少范围')
            elif not target.read_text().strip().endswith('END'):
                raise ValueError('提取边界无效')
            target.replace(out)


def download():
    download_osm()
    for y in (39,40,41):
        for x in (115,116,117):
            name=tile_id(x,y)
            file=CACHE/(name+'.hgt.gz')
            fetch(file,f'https://s3.amazonaws.com/elevation-tiles-prod/skadi/{name[:3]}/{file.name}',False)


def identity(value):
    name = uuid.UUID(value).hex
    for manifest in ('field.xml','app.xml'):
        if ET.parse(ROOT/manifest).find('{*}application').get('id')==name:
            raise ValueError('请使用单独生成的测试应用 ID')
    return name


def package(folder,app_id,key):
    key = Path(key).resolve()
    if not key.is_file() or key.is_relative_to(ROOT):
        raise ValueError('请在仓库外保管开发签名文件')
    # 仅在生成目录写入 Beta 标识，保持常规路线的产品清单不变。
    app_id=identity(app_id)
    print('资源复核通过',check(folder),flush=True)
    manifest = ET.parse(ROOT/'field.xml')
    ET.register_namespace('iq','http://www.garmin.com/xml/connectiq')
    manifest.find('{*}application').set('id',app_id)
    manifest.write(folder/'city.xml',encoding='utf-8',xml_declaration=True)
    resources=folder/'resources'
    resources.mkdir(exist_ok=True)
    shutil.copyfile(ROOT/'resources/icon.png',resources/'icon.png')
    labels=ET.parse(ROOT/'resources/resources.xml')
    labels.find("string[@id='AppName']").text='FR255 Pro BJ'
    labels.write(resources/'resources.xml',encoding='utf-8')
    (folder/'city.jungle').write_text('project.manifest = city.xml\n'
        'base.sourcePath = ../../city;generated\nbase.resourcePath = resources;tiles\n')
    compiler = shutil.which('monkeyc')
    env=os.environ.copy()
    if not compiler and Path('/workspace/ciq/bin/monkeyc').is_file():
        compiler='/workspace/ciq/bin/monkeyc'
        env['JAVA_TOOL_OPTIONS']=env.get('JAVA_TOOL_OPTIONS','')+' -Duser.home=/workspace/ciq-home '+('-Xmx14g' if folder in (OUTPUTS['full'],OUTPUTS['relief'],OUTPUTS['labels'],OUTPUTS['center']) else '-Xmx6g')
    if not compiler:
        raise ValueError('请安装 Connect IQ SDK 和 fr255 设备包')
    name = 'FR255-Pro-BJ-Beta.iq'
    subprocess.run([compiler,'-f','city.jungle','-y',str(key),'-o',name,'-e','-r','-w'],
                   cwd=folder,env=env,check=True)
    print(folder/name)


def build(mode):
    out = OUTPUTS[mode]
    if out.exists():
        raise ValueError(f'{out} 已存在，请移走旧目录或用 --reuse 复用资源')
    if mode=='center':
        from tools.beijing_center import generate as center
        if not OUTPUTS['labels'].exists():
            build('labels')
        center(BASE,CACHE,OUTPUTS['labels'],out)
    elif mode=='labels':
        from tools.beijing_labels import generate as annotate
        if not OUTPUTS['relief'].exists():
            build('relief')
        annotate(OUTPUTS['relief'],CACHE,out)
    elif mode=='hd':
        from tools.beijing_hd import generate as detailed
        standard=OUTPUTS['standard']
        if not standard.exists():
            build('standard')
        detailed(BASE,standard,out)
    else:
        scale,interval = {'lite':(24,120),'standard':(12,40),'full':(4,40),'relief':(4,20)}[mode]
        generate(BASE,CACHE,scale,interval,out)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=OUTPUTS)
    parser.add_argument('--download',action='store_true')
    parser.add_argument('--reuse',action='store_true')
    parser.add_argument('--export',action='store_true')
    args=parser.parse_args()
    os.chdir(ROOT)
    if args.download:
        download()
    if not args.reuse:
        build(args.mode)
    if args.export:
        if not all(os.environ.get(k) for k in ('CIQ_BETA_ID','CIQ_KEY')):
            parser.error('请设置 CIQ_BETA_ID 和 CIQ_KEY')
        package(OUTPUTS[args.mode],os.environ['CIQ_BETA_ID'],os.environ['CIQ_KEY'])
