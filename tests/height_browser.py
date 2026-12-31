"""断网核对西山示例与本机 FIT 的高程、定位和提示。"""
import argparse
from pathlib import Path
import shutil

from playwright.sync_api import sync_playwright

from tools.fit_elevation import inspect


def check(html,folder):
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=shutil.which('chromium'))
        page=browser.new_page(offline=True)
        issues=[]
        page.on('request',lambda r:issues.append(r.url))
        page.on('pageerror',lambda e:issues.append(str(e)))
        page.set_content(html.read_text())
        for width in (320,390,1024):
            page.set_viewport_size({'width':width,'height':840})
            for key,root in [('no-lap','paired'),('lap','height')]:
                page.click('#'+key)
                assert not page.inner_text('#error')
                assert page.locator('.heights svg').count()==2
                for end in ('End','Home'):
                    page.locator('#sample').press(end)
                    assert page.evaluate('''key=>{
                        const [t,h,ref]=examples[key].readings[qs('sample').valueAsNumber];
                        return qs('values').textContent==='第 '+t+' 秒 · FIT '+h.toFixed(1)+' m · DEM '+ref.toFixed(2)+' m';
                    }''',key)
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                for i,k in enumerate(('control','map')):
                    path=folder/root/'combined'/f'{k}.fit'
                    h=inspect(path)
                    actual=page.evaluate('''([key,i])=>analyze(Uint8Array.from(
                        atob(examples[key].fits[i]),c=>c.charCodeAt(0))).height''',[key,i])
                    assert h==actual,(path,h,actual)
                    assert str(h['ascent_m'])+' m' in page.locator('.heights').nth(0).inner_text()
                assert ('超出常见地表范围' in page.inner_text('#result'))==(root=='paired')
            sample=folder/'height/combined/single.fit'
            page.locator('#stock').set_input_files(dict(name='single.fit',mimeType='application/octet-stream',
                                                       buffer=sample.read_bytes()))
            page.locator('.heights svg').wait_for(timeout=4000)
            assert page.locator('.heights svg').count()==1
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            assert '与第 1 圈重合' not in page.inner_text('#result')
            page.click('#clear')
            assert not page.inner_text('#result')
        assert not issues,issues
        browser.close()
    print('三种宽度的西山 FIT 海拔对照、单圈文件和断网测试通过')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('html',type=Path)
    parser.add_argument('folder',type=Path)
    args=parser.parse_args()
    check(args.html,args.folder)
