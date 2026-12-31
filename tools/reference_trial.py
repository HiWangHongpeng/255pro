"""十小时合成活动。模拟定位间隔内折返、逐秒坐标重复，对照带时间的第二条轨迹。"""
import argparse
import csv
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

from tools.fit_crosscheck import check
from tools.lap_report import render
from tools.long_fit_test import generate
from tools.outdoor import audit
from tools.power import COLUMNS


def reference(path):
    # 只用共同的测试时钟和路线计划构造 1 Hz 参考，不从 FIT 反填缺测坐标。
    start = datetime(1989,12,31,tzinfo=timezone.utc)+timedelta(seconds=1104624000)
    with path.open('w',encoding='utf-8') as stream:
        stream.write('<gpx version="1.1" creator="FR255 Pro synthetic" '
                     'xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg>\n')
        for t in range(36011):
            i = t-min(10,max(0,t-15000))
            east = i-min(60,max(0,i-6000))
            north = max(0,30-abs(i-6030))
            lon = 50000*east/36000/111320
            lat = 50000*north/36000/111320
            stamp = (start+timedelta(seconds=t)).isoformat()
            stream.write(f'<trkpt lat="{lat:.10f}" lon="{lon:.10f}"><time>{stamp}</time></trkpt>\n')
        stream.write('</trkseg></trk></gpx>\n')


def run(folder):
    folder.mkdir()
    path = generate(folder,excursion=True,repeats=True)
    reference(path.with_suffix('.reference.gpx'))
    decoded = check(path)
    if decoded['issues']:
        raise ValueError('合成 FIT 计时解码异常')
    row = dict(zip(COLUMNS,map(str,['synthetic','fixture','fixture','test','line','long',
                                   36000,36000,100,100,50,20,'fixture']),strict=True))
    with (folder/'sample.csv').open('w',newline='') as dest:
        writer = csv.DictWriter(dest,fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerow(row)
    result = audit([row],folder)['runs'][0]
    fit = result['fit']
    evidence = fit['reference']
    gap,repeat = evidence['sections']
    if (fit['timer_s']!=36000 or fit['distance_m']!=50000 or fit['over_5s']!=1
            or (gap['kind'],gap['start_s'],gap['end_s'])!=('gap',6000,6060)
            or gap['fit_displacement_m']!=0 or gap['displacement_m']!=0
            or not 41<gap['farthest_m']<42 or not 83<gap['path_m']<84
            or (repeat['kind'],repeat['start_s'],repeat['end_s'])!=('repeat',32410,32428)
            or not 24<repeat['farthest_m']<26 or repeat['fit_displacement_m']!=0
            or not set(evidence['issues']).issubset(result['review'])):
        raise ValueError('合成活动未检出预设的间隔或重复位置')
    html = render([('50 公里 · 间隔中折返与第九小时重复坐标',fit)],
                  notice='合成 10 小时 FIT 和 GPX · 不代表真机实测')
    (folder/'report.html').write_text(html,encoding='utf-8')
    return dict(decoded=decoded,reference=evidence,review=result['review'],
                **{k:fit[k] for k in ('timer_s','elapsed_s','distance_m','timer_gps',
                                      'position_gaps','repeated_positions')})


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path,help='新的测试输出目录')
    args = parser.parse_args()
    result = run(args.folder)
    (args.folder/'report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print('合成 10 小时活动复核完成，请查看 report.html 和 report.json')
