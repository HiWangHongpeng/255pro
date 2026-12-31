"""在临时目录按已发布的制图报告重建诊断程序，不覆盖正式构建资源。"""
import json
from pathlib import Path

from bundle import digest

WRITE_MODES = ('permission','register','session','record')


def build_profiles(folder,source,spec,*,expected_pages=None,with_fault=False,with_counter=False,write_modes=False):
    import os
    import shutil
    import subprocess
    from tempfile import TemporaryDirectory
    from maps import tracks
    from tools.check_navigation import read_pages
    from prepare import bounds_for, mosaic, write_package

    if digest(source)!=spec['gpx'] or spec['corridor_m']!=250 or spec['scale_m']!=4:
        raise ValueError('诊断构建需要对应的路线、250 米走廊和 4 米比例尺')
    route = next(tracks(source))
    bounds = bounds_for(route,250)
    cache = Path('build/cache')
    z,area,files = mosaic(bounds,cache,True)
    osm, = [cache/k for k in spec['inputs'] if k.endswith('.osm') and Path(k).name==k]
    if {p.name:digest(p) for p in [*files,osm]}!=spec['inputs']:
        raise ValueError('缓存输入与原包报告不一致')
    folder.mkdir(parents=True,exist_ok=True)
    if any(folder.iterdir()):
        raise ValueError("请指定空目录，避免混入旧模拟器结果")
    with TemporaryDirectory(dir=folder) as tmp:
        work = Path(tmp)
        out = work/'output'
        out.mkdir()
        write_package(out,source,250,False,route,bounds,files,osm,z,area,'field',None,print)
        actual = json.loads((out/'report.json').read_text())
        if any(actual[key]!=spec[key] for key in actual if key!='programs'):
            raise ValueError('诊断地图与原包制图结果不同')
        if expected_pages:
            pages = read_pages(work/'build')
            if any(len(pages.get(k,[]))!=count for k,count in expected_pages.items()):
                raise ValueError('编译资源与回放窗口的导航页不匹配')
        for part in ('field','source','resources','profile'):
            shutil.copytree(part,work/part)
        for file in ('field.jungle','field.xml','tools/profile-build.sh'):
            shutil.copyfile(file,work/Path(file).name)
        env = os.environ.copy()
        if env.get('CIQ_KEY'):
            env['CIQ_KEY'] = str(Path(env['CIQ_KEY']).resolve())
        if write_modes:
            if with_counter or with_fault:
                raise ValueError('请为写入方式对照使用单独的输出目录')
            from concurrent.futures import ThreadPoolExecutor
            def compile_mode(name):
                subprocess.run(['bash','profile-build.sh','--'+name],cwd=work,env=env,check=True)
            with ThreadPoolExecutor(max_workers=2) as pool:
                list(pool.map(compile_mode,WRITE_MODES))
            for name in WRITE_MODES:
                (work/f'build/{name}.prg').replace(folder/f'{name}.prg')
            return
        subprocess.run(['bash','profile-build.sh'],cwd=work,env=env,check=True)
        if with_counter:
            for target in ('counter','constant'):
                subprocess.run(['bash','profile-build.sh','--'+target],cwd=work,env=env,check=True)
                (work/f'build/{target}.prg').replace(folder/f'{target}.prg')
        if with_fault:
            subprocess.run(['bash','profile-build.sh','--fault'],cwd=work,env=env,check=True)
            (work/'build/fault.prg').replace(folder/'fault.prg')
        (work/'build/probe.prg').replace(folder/'probe.prg')
