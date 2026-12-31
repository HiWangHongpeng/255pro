"""把两次对照的截图和去坐标 FIT 统计写入离线预览。仅适用于已审核的模拟器记录。"""
from base64 import b64encode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

from bundle import digest
from tools.ahead_trial import screenshot
from tools.combined_review import verify

ROOT=Path('docs/measurements/beijing/combined')


def capture(folder,key,*,records=ROOT):
    saved=records/key
    stats=json.loads((saved/'report.json').read_text())
    verify(stats)
    run=folder/'paired/combined'
    for slot in ('map','control'):
        if digest(run/f'{slot}.fit')!=stats[slot]['decoded']['sha256']:
            raise ValueError('模拟 FIT 文件不匹配')
    frames=json.loads((saved/'frames.json').read_text())
    samples=json.loads((saved/'samples.json').read_text())
    timing=samples['series']['map']
    images={}
    index=[]
    checks=[]
    for entry,(ms,code) in zip(frames,timing,strict=True):
        n,stamp,_,_,state,*_=entry
        if ms!=stamp or n!=len(index):
            raise ValueError('画面、时间与内存不对应')
        path=run/'map'/f'{n}.z'
        checks.append(digest(path))
        image_id=checks[-1]
        if image_id not in images:
            png=BytesIO()
            screenshot(run,'map',n).save(png,format='PNG')
            images[image_id]=(len(images),b64encode(png.getvalue()).decode('ascii'))
        index.append([ms,images[image_id][0],state,samples['used_kB'][code]])
    if sha256(''.join(checks).encode()).hexdigest()!=stats['map']['screen']['screens_sha256']:
        raise ValueError('原始画面校验失败')
    rows=[]
    for slot in ('control','map'):
        row=stats[slot]
        rows.append([row['timer_gps'],row['max_gap_s'],row['over_5s'],row['memory']['max_displayed_kB'],
                     row['finish']['lap_to_session_m'],row['timer_s']])
    return dict(images=[data for _,data in images.values()],index=index,rows=rows,
                title='环二环绿道北段' if key=='ring' else '西山三峰连续段',
                states=stats['map']['screen']['states'])


def render(ring,xishan,out):
    runs=[capture(folder,key) for folder,key in ((ring,'ring'),(xishan,'xishan'))]
    template=Path(__file__).with_name('combined_player.html').read_text()
    payload=json.dumps(runs,separators=(',',':')).replace('<',r'\u003c')
    out.write_text(template.replace('/*DATA*/[]',payload),encoding='utf-8')


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('ring','xishan','out'):
        p.add_argument(name,type=Path)
    render(**vars(p.parse_args()))
