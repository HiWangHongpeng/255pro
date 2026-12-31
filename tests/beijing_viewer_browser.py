"""独立可选的 Chromium 断网测试。请指定产物和制图目录。"""
import argparse
import shutil
from playwright.sync_api import sync_playwright
from pathlib import Path
import base64,io
from PIL import Image
import json
from tools.beijing_trial import expected_view,SITES,score
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('html',type=Path)
parser.add_argument('folder',type=Path)
args=parser.parse_args()
f,root=args.html,args.folder
info=json.loads((root/'report.json').read_text())
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=shutil.which('chromium'))
    tab=b.new_page(offline=True,viewport={'width':1024,'height':860})
    errors=[]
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
    for w in [1024,390,320]:
        tab.set_viewport_size({'width':w,'height':880})
        tab.wait_for_timeout(250)
        ready()
        assert tab.evaluate('document.documentElement.scrollWidth<=innerWidth')
        if w==1024:
            assert tab.locator('script[type="text/plain"]').count()==1947
            for n,(name,lon,lat) in enumerate(SITES):
                tab.select_option('#places',value=str(n))
                ready()
                uri=tab.evaluate("""()=>{let v=document.createElement('canvas');v.width=v.height=260;v.getContext('2d').drawImage(c,130-Math.round(c.width/2),130-Math.round(c.height/2));return v.toDataURL()}""")
                im=Image.open(io.BytesIO(base64.b64decode(uri.split(',')[1]))).convert('RGB')
                ratio=score(im,expected_view(root,info,lon,lat))
                print(name,ratio,flush=True)
                assert ratio>=.98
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
        tab.select_option('#places',value='16')
        ready()
        print(w,'ok',flush=True)
    assert not errors,errors
    b.close()
