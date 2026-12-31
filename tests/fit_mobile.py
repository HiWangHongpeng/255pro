"""在断网 Chromium 中用北京模拟器活动和十小时合成记录核对离线页。"""
from pathlib import Path
import argparse
import shutil
from playwright.sync_api import sync_playwright
from tools.activity_fit import inspect
from tools.fit_distance import aligned
from tools.fit_elevation import inspect as elevations

def verify(html,folder,long_folder=None,mile=False):
    def sample_path(mode,slot):
        if mile:
            prefix='manual' if mode=='lap' else 'auto'
            return folder/f'{prefix}-{slot}.fit'
        return folder/mode/(slot+'.fit')

    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=shutil.which('chromium'))
        page=browser.new_page(offline=True)
        errors=[]
        requests=[]
        page.on('pageerror',lambda err:errors.append(str(err)))
        page.on('request',lambda req:requests.append(req.url))
        page.set_content(html.read_text(encoding="utf-8"))
        def read(group,path):
            page.locator('#'+group).set_input_files(dict(name=path.name,mimeType="application/octet-stream",buffer=path.read_bytes()))
            page.locator('#result table').wait_for(timeout=4000)
        def compare(path):
            # 分别用浏览器实现和仓库的 fit-tool 解码原件。检查读数和两种终点偏差。
            expected={}
            stats=inspect(path,capture=lambda rows,windows:expected.update(aligned(rows,windows)))
            actual=page.evaluate("""async () => analyze(new Uint8Array(
                await document.querySelector('#field').files[0].arrayBuffer()))""")
            for left,right in [('points','timer_gps'),('maxGap','max_gap_s'),('over','over_5s'),
                               ('distance','distance_m'),('pauses','pauses'),('manual','manual_laps'),
                               ('auto','distance_laps'),('timer','timer_s')]:
                assert actual[left]==stats[right],(path,left,actual[left],stats[right])
            assert actual['heart']==stats['heart_summary']
            assert actual['height']==elevations(path),actual['height']
            assert actual['aligned']==expected,(actual['aligned'],expected)
            assert page.locator('.comparegrid:not(.heights)>div').count()==1
            if expected['pairs']:
                assert f"{expected['fit_m']:.2f} m" in page.locator('.comparegrid:not(.heights)').inner_text()
            if stats.get('end_trace'):
                assert actual['trace']
                for key,value in actual['trace'].items():
                    assert stats['end_trace'][key]==value,(key,value,stats['end_trace'][key])
            else:
                assert actual['trace'] is None
            gap=actual['longest']
            assert gap['end']-gap['start']==stats['max_gap_s']
            assert '最长间隔在净计时' in page.locator('#result').inner_text()
            assert actual['laps']==len(stats['laps'])
            assert actual['recordLap']==stats['finish']['record_to_lap_m']
            assert actual['recordSummary']==stats['finish']['record_to_session_m']
            assert actual['lapSummary']==stats['finish']['lap_to_session_m']
        for width in (320,390,1024):
            page.set_viewport_size({'width':width,'height':840})
            for mode in ('lap','no-lap'):
                page.locator('#'+mode).click()
                assert page.locator('#result tbody tr').count()==18
                assert not page.locator('#error').inner_text()
                assert ('与第 1 圈重合' in page.locator('#result').inner_text())==(mile or mode=='lap')
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                assert page.locator('#images img').evaluate('im=>im.naturalWidth')==260
                if page.evaluate('!!examples.lap.chart'):
                    for end in ('Home','End'):
                        page.locator('#sample').press(end)
                        ok=page.evaluate('''() => {
                            const mode=document.querySelector('[aria-pressed=true]').id;
                            const slider=document.querySelector('#sample');
                            const row=examples[mode].chart.samples[slider.valueAsNumber];
                            return document.querySelector('#values').textContent.includes('输入第 '+row[0]+' 秒')
                                && document.querySelector('#values').textContent.includes('FIT '+row[1].toFixed(2)+' m');
                        }''')
                        assert ok
                        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                for slot in ('control','map'):
                    path=sample_path(mode,slot)
                    read('field',path)
                    assert not page.locator('#plot').inner_text()
                    if width==390: compare(path)
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                read('stock',sample_path(mode,'control'))
                assert page.locator('thead th').count()==3
                assert page.locator('.comparegrid:not(.heights)>div').count()==2
                page.locator('#clear').click()
                assert not page.locator('#result').inner_text()
        sample=sample_path('lap','map')
        read('field',sample)
        page.locator('#stock').set_input_files(dict(name=sample.name,mimeType="application/octet-stream",buffer=sample.read_bytes()))
        page.locator('#error').get_by_text('两份文件完全相同',exact=False).wait_for(timeout=4000)
        page.locator('#clear').click()
        bad=bytearray(sample.read_bytes())
        bad[-1]^=1
        for raw,msg in ((bytes(bad),'CRC'),(bytes(bad[:100]),'长度'),(b'PK','解压')):
            page.locator('#field').set_input_files(dict(name='bad.fit',mimeType='application/octet-stream',buffer=raw))
            page.locator('#error').get_by_text(msg,exact=False).wait_for(timeout=4000)
            assert not page.locator('#result').inner_text()
        if long_folder:
            for name in ('first','last'):
                read('field',long_folder/name/'synthetic.fit')
                compare(long_folder/name/'synthetic.fit')
                report=page.locator('#result').inner_text()
                assert ('与第 1 圈重合' in report)==(name=='first')
                for text in ('36001','50000 m','10:00:00','1 秒'):
                    assert text in report
        assert not errors,errors
        assert requests==[],requests
        browser.close()
    print('通过离线单文件、双文件、模拟器示例、异常输入及页面宽度检查')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('html',type=Path)
    parser.add_argument('paired',type=Path)
    parser.add_argument('--long',type=Path)
    parser.add_argument('--mile',action='store_true')
    args=parser.parse_args()
    verify(args.html,args.paired,args.long,args.mile)
