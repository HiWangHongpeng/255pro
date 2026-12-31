"""普通内存预算下复测香港密集导航页，输入为插值 GPX，输出不含原始坐标。"""
import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from bundle import digest
from tools.field_stats import summarize

FIRST = 11667
COUNT = 133
DENSE = '8dea5714b6aae15785d808248d308c335eeed14d4c754a92b332475d055fdebf'
WINDOW_SHA = '07cb6d465ac351c9e1ba688c921e1f51a70682fb974bc888acb902c31459ae97'
PAGES = {40012:48,50012:48,50013:39}
SCHEDULE = [('manual',20),('pause',42),('resume',53),('stop',145)]


def window(source,output):
    if digest(source)!=DENSE:
        raise ValueError('请使用 python -m tools.dense_gpx 生成的香港密集路线')
    doc = ET.parse(source)
    segment = doc.find('.//{*}trkseg')
    segment[:] = segment[FIRST:FIRST+COUNT]
    ET.register_namespace('', 'http://www.topografix.com/GPX/1/1')
    doc.write(output,encoding='utf-8',xml_declaration=True)
    if digest(output)!=WINDOW_SHA:
        raise ValueError("回放窗口内容已变化")
    return WINDOW_SHA


def build(folder,source,manifest):
    """在独立目录中，用原包清单锁定的地图缓存和相同编译输入生成诊断版本。"""
    import os
    import shutil
    import subprocess
    from tempfile import TemporaryDirectory
    from maps import tracks
    from tools.check_navigation import read_pages
    from prepare import bounds_for, mosaic, write_package

    spec = json.loads(manifest.read_text())
    if spec['gpx']!=DENSE or digest(source)!=DENSE:
        raise ValueError('需要密集路线原始制图报告和 GPX')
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
        pages = read_pages(work/'build')
        if any(len(pages.get(k,[]))!=count for k,count in PAGES.items()):
            raise ValueError('编译资源与回放窗口的导航页不匹配')
        for part in ('field','source','resources','profile'):
            shutil.copytree(part,work/part)
        for file in ('field.jungle','field.xml','tools/profile-build.sh'):
            shutil.copyfile(file,work/Path(file).name)
        env = os.environ.copy()
        if env.get('CIQ_KEY'):
            env['CIQ_KEY'] = str(Path(env['CIQ_KEY']).resolve())
        subprocess.run(['bash','profile-build.sh'],cwd=work,env=env,check=True)
        window(source,folder/'window.gpx')
        (work/'build/probe.prg').replace(folder/'probe.prg')


def profile_stats(text,expected):
    """诊断字段按有效定位、导航结果、绘制完成的次序输出。"""
    stats = summarize(text,expected)
    if 'quality_counts' not in stats or expected>COUNT:
        raise ValueError('缺少定位日志或帧数超过输入点数')
    pages = []
    positions = []
    uncertain = off = 0
    pending = False
    drawing = False
    for line in text.splitlines():
        if line.startswith('FIX19,'):
            if pending or drawing:
                raise ValueError('上一帧缺少导航结果或绘制记录')
            pending = line.endswith(',1')
        elif line.startswith('NAV25,'):
            seq,key,count,progress,ambiguous,alert = map(int,line.split(',')[1:])
            if not pending or seq!=len(positions)+1:
                raise ValueError('导航回调顺序不匹配')
            pending = False
            drawing = True
            if PAGES.get(key)!=count or ambiguous not in (0,1) or alert not in (0,1):
                raise ValueError('导航页、候选数或状态无效')
            if not 0<=progress<=51710:
                raise ValueError('缺少匹配进度或超出路线范围')
            if not pages or pages[-1]['key']!=key:
                pages.append(dict(key=key,segments=count,first_seq=seq,frames=0))
            pages[-1]['frames'] += 1
            positions.append(progress)
            uncertain += ambiguous
            off += alert
        elif line.startswith('FR08,'):
            row = list(map(int,line.split(',')[1:]))
            if not 0<=row[7]<=row[10]:
                raise ValueError('计算后内存读数超出预算')
            if pending or row[1]!=len(positions) or (row[2]>=0)!=drawing:
                raise ValueError('绘制与导航结果无法对应')
            drawing = False
    if len(positions)!=expected or set(p['key'] for p in pages)!=set(PAGES):
        raise ValueError('导航记录不全或未覆盖两个最密页和相邻页')
    steps = [b-a for a,b in zip(positions,positions[1:])]
    stats['navigation'] = dict(pages=pages,uncertain=uncertain,off=off,
                               start_m=positions[0],end_m=positions[-1],
                               backwards=sum(d<0 for d in steps),max_step_m=max(map(abs,steps)))
    stats['input_points'] = COUNT
    stats['input_minus_fixes'] = COUNT-expected
    return stats


def review(folder,manifest,expected):
    from tools.activity_fit import inspect
    from tools.fit_crosscheck import check
    from tools.outdoor import compare_actions
    from tools.replay_gaps import classify, playback, report

    spec = json.loads(manifest.read_text())
    gpx = folder/'window.gpx'
    if spec['gpx']!=DENSE or digest(gpx)!=WINDOW_SHA:
        raise ValueError('回放输入与密集路线不符')
    release = digest(folder/'field.prg')
    if release!=spec['programs']['field.prg']['sha256']:
        raise ValueError('普通字段与安装包报告不符')
    probe = digest(folder/'probe.prg')
    control = digest(folder/'control.prg')
    if len({probe,release,control})!=3:
        raise ValueError('普通、诊断、纯计时字段必须互不相同')
    log = folder/'profile.csv'
    result = dict(window_sha256=digest(gpx),profile_sha256=digest(log),
                  field_sha256=release,probe_sha256=probe,control_sha256=control,
                  profile=profile_stats(log.read_text(),expected))
    route = playback(gpx)
    actions = [dict(kind=k,at_s=t) for k,t in SCHEDULE]
    paths = {name:folder/(name+'.fit') for name in ('diagnostic','release','repeat','control')}
    if len({digest(p) for p in paths.values()})!=len(paths):
        raise ValueError('不能复用同一份 FIT')
    runs = {}
    for name,path in paths.items():
        fit = inspect(path,replay=gpx,prefix=COUNT-1)
        row = check(path)
        row['operations'] = compare_actions(actions,fit['timeline']['actions'])
        runs[name] = report(path,route,timeline=True)
        row['fixes'] = runs[name]['fixes']
        for item in ('timer_s','elapsed_s','distance_m','timer_gps','max_gap_s',
                     'over_5s','prefix','replay','lap_check','recording_seconds'):
            row[item] = fit[item]
        result[name] = row
    for name,other in [('diagnostic','release'),('release','diagnostic'),
                       ('repeat','control'),('control','repeat')]:
        result[name]['compared_to'] = other
        result[name]['gaps'] = classify(runs[name],runs[other])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--build',type=Path,metavar='DIR')
    mode.add_argument('--review',type=Path,metavar='DIR')
    mode.add_argument('--stats',type=Path,metavar='LOG')
    parser.add_argument('--manifest',type=Path,default=Path('docs/measurements/dense-package.json'))
    parser.add_argument('--expected',type=int,help='独立核对的有效定位帧数')
    args = parser.parse_args()
    if args.build:
        build(args.build,Path('build/hk/dense.gpx'),args.manifest)
        return
    if args.expected is None:
        parser.error('统计和复核需要 --expected')
    if args.stats:
        result = profile_stats(args.stats.read_text(),args.expected)
    else:
        result = review(args.review,args.manifest,args.expected)
    print(json.dumps(result,indent=2,ensure_ascii=False))


if __name__=='__main__':
    main()
