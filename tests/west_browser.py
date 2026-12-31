"""断网复核西山剖面、全程跳转、缩放与回中。"""
from pathlib import Path
import shutil
import sys

from playwright.sync_api import sync_playwright,expect


def check(html):
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=shutil.which('chromium'))
        page=browser.new_page(offline=True)
        issues=[]
        page.on('request',lambda r:issues.append(r.url))
        page.on('pageerror',lambda e:issues.append(str(e)))
        page.set_content(html.read_text())
        assert not issues,issues
        for width in (320,390,1024):
            page.set_viewport_size(dict(width=width,height=840))
            page.click('#first')
            assert '3972 m' in page.inner_text('#height')
            assert page.locator('#hills option').count()==24
            for i in range(1,24):
                page.select_option('#hills',index=i)
                assert '第 '+str(i)+' 坡 L' in page.inner_text('#hill')
                assert ' · 0% · ' in page.inner_text('#hill')
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                page.evaluate('()=>new Promise(r=>requestAnimationFrame(()=>r(true)))')
                expect(page.locator('#msg')).to_have_text('')
            for pos in (25,50,75):
                w=page.locator('#profile').bounding_box()['width']
                page.click('#profile',position=dict(x=w*pos/100,y=40))
                assert abs(page.evaluate('along.valueAsNumber')-51284*pos/100)<220
            for key,km in [('cross','33.20'),('fifty','50.00'),('last','51.28')]:
                page.click('#'+key)
                assert page.inner_text('#km').startswith(km)
                page.evaluate('()=>new Promise(r=>requestAnimationFrame(()=>r(true)))')
                expect(page.locator('#msg')).to_have_text('')
            assert '终点' in page.inner_text('#hill')
            assert '剩余爬升 0 m' in page.inner_text('#height')
            page.click('#plus')
            expect(page.locator('#pos')).to_contain_text('2 米/')
            center=page.inner_text('#pos')
            page.locator('#map').press('ArrowRight')
            expect(page.locator('#pos')).not_to_have_text(center)
            page.click('#follow')
            expect(page.locator('#pos')).to_have_text(center)
            page.click('#reset')
        assert not issues,issues
        browser.close()
    print('西山预览通过断网、三种宽度、23 坡、里程、变焦、平移与回中检查')


if __name__=='__main__':
    check(Path(sys.argv[1]))
