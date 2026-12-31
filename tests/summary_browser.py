"""在断网浏览器核对中心城四组 FIT、原始活动读取和复位。"""
import argparse
from pathlib import Path
import shutil

from playwright.sync_api import sync_playwright

from tools.activity_fit import inspect


def verify(page_path,run):
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=shutil.which('chromium'))
        page=browser.new_page(offline=True)
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('request',lambda r:errors.append(r.url))
        page.set_content(page_path.read_text())
        assert page.locator('#both').get_attribute('aria-pressed')=='true'
        for width in (320,390,1024):
            page.set_viewport_size(dict(width=width,height=850))
            for mode,key in [('none','no-lap'),('near','lap'),('far','far'),('both','both')]:
                page.locator('#'+key).click()
                assert not page.locator('#error').inner_text(),page.locator('#error').inner_text()
                assert page.locator('#images img').evaluate('e=>e.naturalWidth')==260
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                entries=page.evaluate("""key=>examples[key].fits.map(s=>
                    analyze(Uint8Array.from(atob(s),x=>x.charCodeAt(0))))""",key)
                expected=0
                for field,row in zip(('control','map'),entries,strict=True):
                    ref=inspect(run/f'{field}-{mode}.fit')
                    assert row['heart']==ref['heart_summary'],(mode,field,row['heart'],ref['heart_summary'])
                    assert row['lapSummary']==ref['finish']['lap_to_session_m']
                    expected+=ref['heart_summary']['summary_only']
                assert page.locator('#result').inner_text().count('没有正值心率记录')==expected
        def upload(data):
            page.locator('#field').set_input_files(dict(name='local.fit',mimeType='application/octet-stream',buffer=data))
        raw=(run/'map-both.fit').read_bytes()
        upload(raw)
        page.locator('#result table').first.wait_for(timeout=4000)
        assert page.locator('#result h2').first.inner_text()=='本地文件'
        assert not page.locator('#example button[aria-pressed=true]').count()
        upload(raw[:-1]+bytes([raw[-1]^1]))
        page.locator('#error').wait_for(timeout=4000)
        assert 'CRC' in page.locator('#error').inner_text()
        page.locator('#clear').click()
        assert not page.locator('#result').inner_text() and not page.locator('#error').inner_text()
        assert not errors,errors
        browser.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('page',type=Path)
    parser.add_argument('run',type=Path)
    args=parser.parse_args()
    verify(args.page,args.run)
