"""检查合并版模拟截图回放在手机和桌面上的交互以及无网络请求。"""
from pathlib import Path
import shutil
import sys

from playwright.sync_api import sync_playwright


def verify(path):
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=shutil.which('chromium'))
        page=browser.new_page(offline=True)
        errors=[]
        page.on('request',lambda req:errors.append(req.url))
        page.on('pageerror',lambda exc:errors.append(str(exc)))
        page.set_content(path.read_text())
        for width in (320,390,1024):
            page.set_viewport_size(dict(width=width,height=900))
            for n in (0,1):
                page.locator('#choices button').nth(n).click()
                assert page.locator('#rows tr').count()==6
                for i,title in enumerate(('自由看图','活动已暂停','路线跟随','已确认偏航','已回到路线')):
                    page.locator('#marks button').nth(i).click()
                    assert page.locator('#state').inner_text()==title
                    page.wait_for_function("() => document.getElementById('watch').naturalWidth===260")
                page.locator('#reset').click()
                assert page.locator('#range').input_value()=='0'
                page.locator('#speed').select_option('10')
                page.locator('#play').click()
                page.wait_for_function("() => document.getElementById('range').valueAsNumber>=8")
                page.locator('#play').click()
                page.locator('#range').press('End')
                assert page.locator('#range').input_value()=='799'
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        assert not errors,errors
        browser.close()
    print('两份模拟回放在三种宽度下完成离线检查')


if __name__=='__main__':
    verify(Path(sys.argv[1]))
