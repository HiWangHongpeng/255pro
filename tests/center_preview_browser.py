"""可选的手机预览离线浏览器测试。"""
from pathlib import Path
import argparse
import shutil
from playwright.sync_api import sync_playwright
import numpy as np
import base64
from io import BytesIO
from PIL import Image
from tools.beijing_trial import expected_view
from tools.center_review import read
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('html',type=Path)
parser.add_argument('city',type=Path)
args=parser.parse_args()
city=args.city
config=read(city/'report.json')
def pixel_check(t):
    t.wait_for_function("!raf && !$('message').textContent")
    lon,lat,scale,src=t.evaluate("[lon,lat,mpp,$('map').toDataURL()]")
    actual=np.asarray(Image.open(BytesIO(base64.b64decode(src.split(',')[1]))).convert('RGB'))
    ref=np.asarray(expected_view(city,config,lon,lat,active=scale==2))
    mask=np.ones((260,260),bool)
    mask[121:139,121:139]=False
    mask[201:236,91:169]=False
    assert np.array_equal(actual[mask],ref[mask]),(lon,lat,scale,np.sum((actual[mask]!=ref[mask]).any(axis=1)))
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=shutil.which('chromium'),headless=True)
    ctx=b.new_context(offline=True)
    for w in (320,390,1024):
        t=ctx.new_page()
        errors=[]
        t.on('pageerror',lambda e:errors.append(str(e)))
        t.on('request',lambda req:errors.append(req.url) if req.url.startswith('http') else None)
        t.set_viewport_size({'width':w,'height':880})
        t.set_content(args.html.read_text())
        t.wait_for_function("!raf && !$('message').textContent")
        print(w,t.locator('#coords').inner_text(),t.locator('#level').inner_text(),errors,flush=True)
        pixel_check(t)
        assert t.evaluate('document.body.scrollWidth<=window.innerWidth')
        t.click('#pair')
        t.wait_for_function("!raf && !$('message').textContent")
        assert t.locator('#base').is_visible()
        assert t.evaluate('document.body.scrollWidth<=window.innerWidth')
        t.click('#leave')
        t.wait_for_function("!raf && mpp===4")
        pixel_check(t)
        t.click('#enter')
        t.wait_for_function("!raf && mpp===2")
        pixel_check(t)
        for i in range(6):
            t.select_option('#places',str(i))
            pixel_check(t)
        for query in ['缺少坐标','116.0，40.3']:
            t.fill('#address',query)
            t.locator('#address').press('Enter')
            assert t.locator('#warning').inner_text()
        t.fill('#address','116.39750，39.91600')
        t.locator('#address').press('Enter')
        t.wait_for_function("!raf && lon===116.3975 && lat===39.916")
        assert not t.locator('#warning').inner_text()
        pixel_check(t)
        start=t.locator('#coords').inner_text()
        t.locator('#map').scroll_into_view_if_needed()
        box=t.locator('#map').bounding_box()
        t.mouse.move(box['x']+120,box['y']+100)
        t.mouse.down()
        t.mouse.move(box['x']+60,box['y']+90,steps=5)
        t.mouse.up()
        t.wait_for_function("!raf && !$('message').textContent")
        assert start!=t.locator('#coords').inner_text()
        t.locator('#map').press('ArrowRight')
        t.click('#play')
        t.wait_for_function('sec>0 && sec<10')
        t.click('#play')
        t.locator('#time').press('End')
        t.wait_for_function('sec===200 && !raf')
        pixel_check(t)
        t.click('#reset')
        t.wait_for_function('sec===0 && !raf')
        assert not errors,errors
        print('通过',w,flush=True)
        t.close()
    b.close()
