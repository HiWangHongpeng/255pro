"""检查回放对照页可断网切换定位点、查看原始帧。"""
from pathlib import Path
import shutil
import sys

from playwright.sync_api import sync_playwright


def check(html):
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=shutil.which('chromium'))
        page=browser.new_page(offline=True)
        issues=[]
        page.on('request',lambda req:issues.append(req.url))
        page.on('pageerror',lambda err:issues.append(str(err)))
        page.set_content(html.read_text())
        assert not issues,issues
        for width in (320,390,1024):
            page.set_viewport_size(dict(width=width,height=840))
            page.select_option('#gaps','122')
            assert '122 秒' in page.inner_text('#pos')
            assert '未见' in page.inner_text('#values')
            assert page.locator('#values tr').count()==5
            page.click('#prior')
            page.click('#next')
            assert page.input_value('#at')=='122'
            page.click('#left')
            assert page.input_value('#at')=='121'
            page.click('#right')
            assert page.input_value('#at')=='122'
            assert page.evaluate('''async()=>{
              for(const t of targets){
                show(t)
                if(document.documentElement.scrollWidth>innerWidth||document.images.length===0)return false
                await Promise.all([...document.images].map(img=>img.decode()))
                if(![...document.images].every(img=>img.naturalWidth===260))return false
              }
              return true
            }''')
            page.press('#at','Home')
            assert page.is_disabled('#left')
            page.press('#at','End')
            assert page.is_disabled('#right')
            page.click('#chart',position=dict(x=114,y=6))
            assert int(page.input_value('#at'))<17
        assert not issues,issues
        browser.close()
    print('三个宽度、所有疑点、定位截图和断网操作通过')


if __name__=='__main__':
    check(Path(sys.argv[1]))
