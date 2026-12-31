"""只用已归档的西山模拟器活动，复核计划停止位置和 GPX 尾部缓冲的影响。"""
import argparse
from base64 import b64encode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from bundle import PROJECT,digest
from tools.activity_fit import distance_m,inspect,marker_issues,reference_points
from tools.ahead_trial import screenshot
from tools.fit_crosscheck import check

ROOT=PROJECT/'docs/measurements/beijing'
STOP=200
SHOTS={'west51':(400,'a5b2f317f9b61053677fed4355abc285608065c28ace33d1835038da7f30bf93'),
       'timing':(101,'116820f57c2f67a8eba8ded5d3ea6936c0b97928d259d700f7b2cba863cc50f2')}


def markers(path,stop):
    if digest(path)!=json.loads((ROOT/'timing/report.json').read_text())['playback']:
        raise ValueError('只支持已核对的西山回放输入')
    pts=ET.parse(path).findall('.//{*}trkpt')
    if stop not in (STOP,STOP+5) or len(pts)!=STOP+6:
        raise ValueError('回放结束时刻错误')
    new=ET.Element('gpx',version='1.1',creator='FR255 Pro simulator markers',
                   xmlns='http://www.topografix.com/GPX/1/1')
    track=ET.SubElement(new,'trk')
    ET.SubElement(track,'name').text=f'仅供模拟对照 · 输入第 0 和 {stop} 秒'
    part=ET.SubElement(track,'trkseg')
    for p in (pts[0],pts[stop]):
        ET.SubElement(part,'trkpt',lat=p.attrib['lat'],lon=p.attrib['lon'])
    return ET.tostring(new,encoding='unicode')


def readings(file,gpx):
    d=inspect(file,markers=gpx)
    return dict(first_m=d['first_m'],last_m=d['last_m'],ends_ok=d['ends_ok'],
                lap_m=d['finish']['lap_to_marker_m'],session_m=d['finish']['session_to_marker_m'],
                exceeded=d['marker_exceeded'],issues=marker_issues(d))


def build(first,second,out):
    out.mkdir(parents=True,exist_ok=True)
    samples={}
    report={}
    for limit,key in [(STOP,'markers'),(STOP+5,'buffer')]:
        text=markers(first/'map.gpx',limit)
        samples[key]=text
        (out/f'{key}.gpx').write_text(text+'\n')
    points=reference_points(first/'map.gpx')
    report['shift_m']=round(distance_m(points[STOP],points[-1]),3)
    for folder,source,mode in [(first,'west51','lap'),(second,'timing','no-lap')]:
        saved=json.loads((ROOT/source/'report.json').read_text())
        if digest(folder/'map.gpx')!=digest(first/'map.gpx'):
            raise ValueError('回放输入不一致')
        fits=[]
        rows=report[source]={}
        for slot in ('control','map'):
            file=folder/(slot+'.fit')
            raw=file.read_bytes()
            expected=saved[slot]['decoded']['sha256']
            if sha256(raw).hexdigest()!=expected or check(file)['sha256']!=expected:
                raise ValueError('模拟 FIT 与已复核版本不同')
            fits.append(b64encode(raw).decode('ascii'))
            ref=saved[slot]
            rows[slot]=dict(sha256=expected,record_s=ref['fixes'][-1][1],lap_s=ref['lap_inputs'][-1],
                            session_s=ref['summary_input'],markers=readings(file,out/'markers.gpx'),
                            buffer=readings(file,out/'buffer.gpx'))
        frame,expected=SHOTS[source]
        shot=screenshot(folder,'map',frame)
        if sha256(shot.tobytes()).hexdigest()!=expected:
            raise ValueError('非存档表盘截图')
        buf=BytesIO()
        shot.save(buf,format='PNG')
        samples[mode]=dict(fits=fits,image=b64encode(buf.getvalue()).decode('ascii'))
    template=Path(__file__).with_name('fit_mobile.html').read_text()
    page=template.replace('const examples = null;',f'const examples = {json.dumps(samples)};')
    (out/'review.html').write_text(page)
    (out/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('first','second','out'):
        parser.add_argument(name,type=Path)
    build(**vars(parser.parse_args()))
