"""复核浏览器合成观察记录与 10 小时合成 FIT，不读取真机活动或电量。"""
import argparse
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.long_fit_test import generate
from tools.observer_check import compare
from tools.lap_clock_report import render
from tools.outdoor import audit
from tools.power import COLUMNS


def read(text):
    return [(r['kind'],float(r['at_s'])) for r in csv.DictReader(text.splitlines())]


def run(folder,source):
    path = generate(folder)
    for suffix in ['.events.csv','.observer.json']:
        dest = path.with_suffix(suffix)
        contents = (source/dest.name).read_text(encoding='utf-8')
        if suffix.endswith('csv') and read(contents)!=read(dest.read_text()):
            raise ValueError('浏览器导出的原厂操作与合成计划不一致')
        dest.write_text(contents,encoding='utf-8')
    result = compare(path)
    if len(result['action_check']['matched'])!=52 or result['issues']:
        raise ValueError('合成活动操作或计时异常')
    view = result['map_visibility']
    expected = dict(shown_s=28800,away_s=5400,unknown_s=1800,timer_s=36000,
                    after_stop_s=0,min_fraction=.8,max_fraction=.85,threshold='at_least')
    if view['observer']!=expected or view['fit']!=expected:
        raise ValueError('可见时长计算异常')
    # 表中起终电量均为占位，不能作为真机测量结果。
    row = dict(zip(COLUMNS,map(str,['synthetic','fixture','fixture','test','line','long',
                                   36000,28800,100,20,50,20,'fixture'])))
    run = audit([row],folder)['runs'][0]
    if (run['fit']['map_visibility']!=dict(view,declared_s=28800) or
            run['review']!=run['fit']['source']['issues'] or not run['review']):
        raise ValueError('户外批量复核结果或来源告警异常')
    page = render(result).replace('FR255 · 单次活动 / 操作表与 FIT',
                                  '合成测试 · 加速时钟与开发编码器生成的 FIT，未测量手表或电池')
    report = dict(source='synthetic',matched=len(result['action_check']['matched']),
                  recorded=run['fit']['timer_gps'],map_visibility=run['fit']['map_visibility'],
                  review=run['review'])
    return report,page


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path,help='tests/observer_browser.py 的输出目录')
    parser.add_argument('--html',type=Path,help='可选的合成复核页')
    args = parser.parse_args()
    if args.html and args.html.suffix.lower()!='.html':
        parser.error('复核页请使用 .html 扩展名')
    with TemporaryDirectory() as tmp:
        report,page = run(Path(tmp),args.source)
    if args.html:
        args.html.write_text(page,encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))
