"""在断网 Chromium 中实测两版西山画面的逐点切换。"""
from pathlib import Path
import shutil
import sys

from playwright.sync_api import sync_playwright


def verify(path):
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=shutil.which('chromium'))
        tab=browser.new_page(offline=True)
        issues=[]
        tab.on('request',lambda req:issues.append(req.url))
        tab.on('pageerror',lambda exc:issues.append(str(exc)))
        tab.set_content(path.read_text())
        count=tab.evaluate("()=>data.seconds.length")
        for width in (320,390,1024):
            tab.set_viewport_size(dict(width=width,height=840))
            seek=tab.locator('#seek')
            seek.press('Home')
            assert tab.locator('#prev').is_disabled()
            tab.click('#next')
            assert seek.input_value()=='1'
            tab.click('#prev')
            tab.click('#play')
            tab.wait_for_function('()=>seek.valueAsNumber>0')
            tab.click('#play')
            assert tab.inner_text('#play')=='逐点播放'
            seek.press('End')
            assert tab.locator('#next').is_disabled()
            assert int(seek.input_value())==count-1
            assert tab.evaluate('document.documentElement.scrollWidth<=innerWidth')
        for n in range(count):
            seek.fill(str(n))
            tab.wait_for_function('()=>Array.from(document.images).every(i=>i.complete&&i.naturalWidth===260)')
            assert tab.inner_text('#pos')==f'位置 {n+1} / {count}'
            assert tab.evaluate("()=>Array.from(document.querySelectorAll('strong')).every(e=>e.textContent.length>0)")
        assert not issues,issues
        print(count,'组，三种宽度，离线交互通过')
        browser.close()


if __name__=='__main__':
    verify(Path(sys.argv[1]))
