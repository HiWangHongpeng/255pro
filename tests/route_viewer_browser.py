"""在断网 Chromium 验证北京山地、绿道及香港长线三条预览。"""
from pathlib import Path
import shutil
import sys
from playwright.sync_api import sync_playwright


def verify(page_file):
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=shutil.which('chromium'))
        page=browser.new_page(offline=True)
        errors=[]
        page.on('request',lambda req:errors.append(req.url))
        page.on('pageerror',lambda exc:errors.append(str(exc)))
        page.set_content(page_file.read_text())
        for width in (320,390,1024):
            page.set_viewport_size(dict(width=width,height=900))
            for i,n in enumerate((3,0,14)):
                page.locator('#choices button').nth(i).click()
                page.wait_for_function('img.naturalWidth>0')
                assert page.locator('#hills button').count()==n
                assert page.locator('#km').inner_text()=='0.00 km'
                page.locator('#profile').click()
                page.locator('#zoom').click()
                assert page.locator('#zoom').inner_text()=='查看全程'
                assert page.evaluate('''()=>{
                    const x=canvas.width/2,y=canvas.height/2;
                    const pixel=canvas.getContext('2d').getImageData(x,y,1,1).data;
                    return pixel[0]>235 && pixel[1]<100;
                }''')
                if n:
                    page.locator('#hills button').first.click()
                    assert '爬坡中' in page.locator('#stage').inner_text()
                else:
                    assert '低起伏' in page.locator('#gain').inner_text()
                page.locator('#pos').press('End')
                assert page.locator('#left').inner_text()=='0.00 km'
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        assert not errors,errors
        browser.close()
    print('三条路线在三种宽度下通过离线预览检查')


if __name__=='__main__':
    verify(Path(sys.argv[1]))
