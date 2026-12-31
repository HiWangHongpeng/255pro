"""可选端到端测试。用本机无头 Chromium 和受控时钟验证离线记录、文件下载与恢复。"""
import argparse
import csv
import io
import json
from pathlib import Path
import shutil

from playwright.sync_api import sync_playwright, expect


def check(browser,width,folder):
    html = Path('docs/observer.html').read_text()
    context = browser.new_context(viewport={'width':width,'height':840},accept_downloads=True)
    page = context.new_page()
    errors = []
    page.on('pageerror',lambda e: errors.append(str(e)))
    url = 'https://fr255.test/observer.html'

    def local(route):
        if route.request.url==url:
            route.fulfill(content_type='text/html',body=html)
        else:
            errors.append(route.request.url)
            route.abort()

    page.route('**/*',local)
    page.add_init_script("""
        window.ms=0;
        window.jump=0;
        Date.now=()=>1700000000000+window.ms+window.jump;
        performance.now=()=>window.ms;
    """)
    page.on('dialog',lambda d:d.accept())
    page.goto(url)
    selector = lambda name: page.locator('#'+name)

    def click(name,ms):
        page.evaluate('(value)=>window.ms=value',ms)
        selector(name).click()

    def download(name,expected):
        with page.expect_download() as received:
            selector(name).click()
        file = received.value
        assert file.suggested_filename==expected,file.suggested_filename
        return file.path().read_text()

    def layout():
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert page.evaluate("document.querySelector('#total').scrollWidth<=document.querySelector('#total').clientWidth")

    layout()
    assert selector('csv').is_disabled() and selector('manual').is_disabled()
    selector('run').fill('../bad')
    click('primary',0)
    assert selector('phase').inner_text()=='待开始'
    selector('run').fill('field01')
    click('primary',1000)
    click('distance',411000)
    click('manual',528000)
    click('undo',529000)
    click('manual',563000)
    click('primary',631125)
    assert selector('manual').is_disabled()
    page.evaluate('window.ms=638125')
    expect(selector("paused")).to_have_text("00:00:07")
    assert selector('net').inner_text()=='00:10:30'
    layout()
    if folder:
        page.screenshot(path=folder/f'paused-{width}.png',full_page=True)
    click('primary',641125)
    click('distance',1021000)
    click('stop',36011000)
    click('primary',36017765)
    layout()
    assert selector('total').inner_text()=='10:00:10.0'
    assert selector('net').inner_text()=='10:00:00'
    assert selector('paused').inner_text()=='00:00:10'
    text = download('csv','field01.events.csv')
    assert list(csv.reader(io.StringIO(text)))==[
        ['kind','at_s'],['distance','410.000'],['manual','562.000'],
        ['pause','630.125'],['resume','640.125'],['distance','1020.000'],['stop','36010.000']]
    backup = download('backup','field01.observer.json')
    log = json.loads(backup)
    assert log['undo']==[dict(at_ms=528000,removed=dict(kind='manual',ms=527000))]
    assert log['events'][-1]==dict(kind='save',ms=36016765) and not log['warnings']
    if folder:
        (folder/'field01.events.csv').write_text(text)
        (folder/'field01.observer.json').write_text(backup)
    page.reload()
    assert selector('total').inner_text()=='10:00:10.0'
    assert download('csv','field01.events.csv')==text
    click('clear',0)
    selector('run').fill('field02')
    click('primary',1000)
    click('primary',2000)
    click('stop',5000)
    assert '未记录恢复' in selector('warning').inner_text()
    download('csv','field02.review.csv')
    click('undo',6000)
    click('primary',7000)
    click('stop',9000)
    assert selector('net').inner_text()=='00:00:03'
    download('csv','field02.events.csv')
    click('clear',10000)
    selector('run').fill('field03')
    click('primary',12000)
    page.evaluate('window.jump=4500')
    click('stop',14000)
    assert '超过 1 秒' in selector('warning').inner_text()
    download('csv','field03.review.csv')
    click('clear',15000)
    selector('run').fill('field04')
    click('primary',16000)
    click('manual',20000)
    page.reload()
    assert '重载' in selector('warning').inner_text()
    click('stop',10000)
    download('csv','field04.review.csv')
    click('clear',20000)
    assert selector('initial').input_value()==''
    selector('run').fill('synthetic')
    selector('initial').select_option('shown')
    click('primary',0)
    assert selector('phase').inner_text()=='计时中', selector('warning').inner_text()
    click('shown',100)
    assert selector('count').inner_text()=='1'
    actions = [(i*720000+(10000 if i*720>15000 else 0),'manual' if i==25 else 'distance')
               for i in range(1,50)]
    actions += [(7200000,'away'),(9000000,'unknown'),(10800000,'shown'),
                (15000000,'primary'),(15003000,'away'),(15010000,'primary'),
                (18610000,'shown'),(36010000,'stop'),(36016125,'primary')]
    for ms,kind in sorted(actions):
        click(kind,ms)
        if ms==9000000:
            click('undo',ms)
            assert selector('away').get_attribute('aria-pressed')=='true'
            click('unknown',ms)
        if ms==15003000:
            assert '11400.000 秒' in selector('mapReadout').inner_text()
            layout()
    layout()
    assert selector('shown').is_disabled()
    assert '28800.000 秒 · 未确认 1800.000 秒 · 占比 80% 至 85%' in selector('mapReadout').inner_text()
    if folder:
        page.screenshot(path=folder/f'map-{width}.png',full_page=True)
    csv_text=download('csv','synthetic.events.csv')
    assert len(csv_text.splitlines())==53 and 'shown' not in csv_text
    json_text=download('backup','synthetic.observer.json')
    log=json.loads(json_text)
    assert log['initial']=='shown' and log['version']==2 and len(log['events'])==59
    if folder:
        (folder/'synthetic.events.csv').write_text(csv_text)
        (folder/'synthetic.observer.json').write_text(json_text)
    page.reload()
    assert '80% 至 85%' in selector('mapReadout').inner_text()
    assert download('backup','synthetic.observer.json')==json_text
    click('clear',40000000)
    selector('run').fill('field05')
    selector('initial').select_option('unknown')
    click('primary',0)
    click('primary',1000)
    click('shown',2000)
    click('stop',3000)
    assert '未记录恢复' in selector('warning').inner_text()
    assert '可见 0.000 秒 · 未确认 1.000 秒' in selector('mapReadout').inner_text()
    download('csv','field05.review.csv')
    # 另一页写入不能被过期的副本覆盖。即使刚从旧页重载，仍须发现真正的冲突。
    other = page.context.new_page()
    other.route('**/*',local)
    other.goto(url)
    other.on('dialog',lambda d:d.accept())
    other.locator('#clear').click()
    expect(selector('warning')).to_contain_text('其他页面')
    assert page.evaluate("localStorage.getItem('fr255-observer-v1')===null")
    other.close()
    assert not errors,errors
    context.close()


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,help='可选的新目录，保留测试截图和合成日志')
    args = parser.parse_args()
    if args.output:
        args.output.mkdir(parents=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=shutil.which('chromium'),headless=True)
        for width in (320,390,1080):
            check(browser,width,args.output)
            print(width,'通过',flush=True)
        browser.close()
