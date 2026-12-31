"""独立可选的 Chromium 断网测试。请指定产物和制图目录。"""
import argparse
import shutil
from playwright.sync_api import sync_playwright
from pathlib import Path
import base64,io
from PIL import Image
import json
from tools.beijing_trial import expected_view,score
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('html',type=Path)
parser.add_argument('folder',type=Path)
parser.add_argument('--compact',action='store_true')
args=parser.parse_args()
f,root=args.html,args.folder
info=json.loads((root/'report.json').read_text())
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=shutil.which('chromium'))
    tab=b.new_page(offline=True,viewport={'width':1024,'height':860})
    errors=[]
    tab.on('request',lambda req:errors.append(req.url))
    tab.on('pageerror',lambda ex:errors.append(str(ex)))
    tab.set_default_timeout(20000)
    raw=f.read_text()
    tab.evaluate("()=>{document.open()}")
    for i in range(0,len(raw),1024**2):
        tab.evaluate("part=>{document.write(part)}",raw[i:i+1024**2])
    tab.evaluate("()=>{document.close()}")
    print('loaded',errors,flush=True)
    def ready():
        for _ in range(100):
            if tab.evaluate("() => !frame && !document.getElementById('msg').textContent"):return
            tab.wait_for_timeout(60)
        raise AssertionError((errors,tab.inner_text("#msg")))
    ready()
    if 'labels' in info:
        assert all(str(h)+' m' in tab.inner_text('#numbers') for h in (900,1100))
    if args.compact:
        assert '局部预览' in tab.title()
    def route_tests():
        field=tab.locator('#file')
        def load(body):
            xml=('<gpx xmlns="http://www.topografix.com/GPX/1/1">'+body+'</gpx>').encode()
            field.set_input_files(dict(name='本地 <样例>.gpx',mimeType='application/gpx+xml',buffer=xml))
        if tab.locator('#examples button').count():
            for i,d in enumerate(('16.39','8.41')):
                tab.locator('#examples button').nth(i).click()
                ready()
                assert tab.inner_text('#km')==f'0.00 / {d} 公里'
                assert tab.evaluate('document.documentElement.scrollWidth<=innerWidth')
                tab.click('#last')
                ready()
                assert tab.inner_text('#km')==f'{d} / {d} 公里'
                tab.click('#first')
                ready()
                assert tab.inner_text('#km')==f'0.00 / {d} 公里'
        load('<trk><trkseg><trkpt lon="116.19049" lat="39.98979"/><trkpt lon="116.19049" lat="39.98979"/><trkpt lon="116.19049" lat="39.99979"/></trkseg></trk>')
        tab.wait_for_function("()=>document.getElementById('name').textContent==='本地 <样例>.gpx'")
        ready()
        assert tab.inner_text('#km')=='0.00 / 1.11 公里'
        tab.locator('#along').fill('557')
        ready()
        assert tab.inner_text('#km')=='0.56 / 1.11 公里'
        assert '116.19049, 39.99479' in tab.inner_text('#pos')
        assert tab.evaluate("""()=>{const p=ctx.getImageData(Math.floor(c.width/2),Math.floor(c.height/2)-25,1,1).data;return p[0]===0&&p[1]===255&&p[2]===255}""")
        assert tab.evaluate('document.documentElement.scrollWidth<=innerWidth')
        tab.click('#clear')
        ready()
        assert not tab.is_visible('#route') and tab.evaluate('path.length===0')
        if args.compact:
            load('<rte><rtept lon="116" lat="40"/><rtept lon="116.02" lat="40"/></rte>')
            tab.wait_for_selector('#warning:not(:empty)')
            assert '超出' in tab.inner_text('#warning') and not tab.is_visible('#route'),tab.inner_text('#warning')
        load('<rte><rtept lon="116.19" lat="40"/><rtept lon="116.21" lat="40"/></rte>')
        tab.wait_for_selector('#route')
        assert '1.71' in tab.inner_text('#km')
        for invalid,reason in [
            ('<trk><trkseg/><trkseg/></trk>','连续'),
            ('<rte><trkpt/></rte>','混用'),
            ('<rte><rtept lat="40"/></rte>','经纬度'),
            ('<rte><rtept lon="0" lat="0"/><rtept lon="116" lat="40"/></rte>','超出'),
            ('<rte><rtept lon="116.19" lat="40"/><rtept lon="116.19" lat="40"/></rte>','太短'),
            ('<rte>','无法读取')]:
            load(invalid)
            tab.wait_for_selector('#warning:not(:empty)')
            assert reason in tab.inner_text('#warning') and not tab.is_visible('#route'),tab.inner_text('#warning')
    for w in [1024,390,320]:
        tab.set_viewport_size({'width':w,'height':880})
        tab.wait_for_timeout(250)
        ready()
        assert tab.evaluate('document.documentElement.scrollWidth<=innerWidth')
        if w==1024:
            count=tab.locator('script[type="text/plain"]').count()
            assert (0<count<100) if args.compact else count==1947
            for n,(name,lon,lat) in enumerate(tab.evaluate('g.sites')):
                tab.select_option('#places',value=str(n))
                ready()
                uri=tab.evaluate("""()=>{let v=document.createElement('canvas');v.width=v.height=260;v.getContext('2d').drawImage(c,130-Math.round(c.width/2),130-Math.round(c.height/2));return v.toDataURL()}""")
                im=Image.open(io.BytesIO(base64.b64decode(uri.split(',')[1]))).convert('RGB')
                ratio=score(im,expected_view(root,info,lon,lat))
                print(name,ratio,flush=True)
                assert ratio>=.98
        if 'labels' in info:
            tab.fill('#coords','116.0256578,40.06533395')
            tab.click('button[type=submit]')
            ready()
            items=tab.locator('#numbers button')
            assert items.count()==2 and all(str(h)+' m' in tab.inner_text('#numbers') for h in (900,1100))
            assert tab.evaluate('document.documentElement.scrollWidth<=innerWidth')
            items.first.click()
            ready()
            assert items.first.get_attribute('aria-pressed')=='true'
            items.last.click()
            ready()
            assert items.first.get_attribute('aria-pressed')=='false'
            assert items.last.get_attribute('aria-pressed')=='true'
            tab.select_option('#places',value='0')
            ready()
            assert not items.count() and '没有完整' in tab.inner_text('#numbers')
        else:
            assert tab.locator('#levels').is_hidden()
        tab.click('#minus')
        assert tab.evaluate("()=>k===1")
        tab.click('#plus')
        tab.click('#watch')
        assert tab.get_attribute('#watch','aria-pressed')=='false'
        tab.click('#watch')
        assert tab.get_attribute('#watch','aria-pressed')=='true'
        tab.click('#reset')
        tab.fill('#coords','116.19049,39.98979')
        tab.click('button[type=submit]')
        ready()
        tab.locator('#map').focus()
        a=tab.inner_text('#pos')
        tab.keyboard.press('ArrowRight')
        ready()
        assert tab.inner_text('#pos')!=a
        box=tab.locator('#map').bounding_box()
        before=tab.inner_text('#pos')
        tab.mouse.move(box['x']+80,box['y']+60)
        tab.mouse.down()
        tab.mouse.move(box['x']+120,box['y']+60,steps=5)
        tab.mouse.up()
        ready()
        assert tab.inner_text('#pos')!=before
        tab.fill('#coords','0,0')
        tab.click('button[type=submit]')
        assert '没有北京底图' in tab.inner_text('#msg')
        tab.select_option('#places',value='1' if args.compact else '16')
        ready()
        route_tests()
        print(w,'ok',flush=True)
    assert not errors,errors
    b.close()
