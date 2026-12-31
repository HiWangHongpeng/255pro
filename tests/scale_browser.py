"""断网核对所有模拟器截图和同视野切换。"""
from pathlib import Path
import shutil
import sys

from playwright.sync_api import sync_playwright

from tools.beijing_trial import SITES


def check(path):
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=shutil.which('chromium'))
        page=browser.new_page(offline=True)
        issues=[]
        page.on('request',lambda req:issues.append(req.url))
        page.on('pageerror',lambda e:issues.append(str(e)))
        page.set_content(path.read_text())
        assert not issues,issues
        assert '14.20% 降至 1.52%' in page.inner_text('#stats')
        for width in (320,390,1024):
            page.set_viewport_size(dict(width=width,height=840))
            page.click('#prev')
            assert page.input_value('#site')=='17'
            page.click('#next')
            for i,(name,*_) in enumerate(SITES):
                page.select_option('#site',str(i))
                assert name in page.inner_text('#location')
                assert page.evaluate('''async()=>{
                    await Promise.all([...document.images].map(img=>img.decode()))
                    return [...document.images].every(img=>img.naturalWidth===260&&img.naturalHeight===260)
                }''')
                for button,zoom in [('equal',3),('device',1)]:
                    page.click('#'+button)
                    assert page.get_attribute('#'+button,'aria-pressed')=='true'
                    assert page.evaluate('''z=>document.documentElement.scrollWidth<=innerWidth&&
                      Math.abs(by('old').getBoundingClientRect().width/by('fresh').getBoundingClientRect().width-z)<.01''',zoom)
            page.click('#next')
            assert page.input_value('#site')=='0'
        assert not issues,issues
        browser.close()
    print('标准版和 20 米版 18 对截图、原比例及对齐切换已在三种宽度断网测试')


if __name__=='__main__':
    check(Path(sys.argv[1]))
