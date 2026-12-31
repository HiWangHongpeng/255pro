"""离线核对两轮西山模拟数据、本地 FIT 与 GPX，以及十小时合成记录。"""
import argparse
import json
from pathlib import Path
import shutil

from playwright.sync_api import sync_playwright, expect

from tools.marker_trial import readings


def verify(folder, run, long=None):
    report = json.loads((folder/'report.json').read_text())
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=shutil.which('chromium'))
        page = browser.new_page(offline=True)
        errors, requests = [], []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('request', lambda e: requests.append(e.url))
        page.set_content((folder/'review.html').read_text())
        loc = page.locator

        def upload(field, path):
            loc('#'+field).set_input_files(dict(name=path.name, mimeType='application/octet-stream',
                                                 buffer=path.read_bytes()))

        def check(*groups):
            rows = loc('#marks tbody tr')
            expect(rows).to_have_count(4)
            for i, key in enumerate(['first_m', 'last_m', 'lap_m', 'session_m']):
                cells = rows.nth(i).locator('td')
                expect(cells).to_have_count(len(groups)+1)
                for j, values in enumerate(groups):
                    d = values[key]
                    cell = cells.nth(j+1)
                    assert f'{d:.2f} m' in cell.inner_text()
                    assert ('超过 30 米' if d>30 else '30 米内') in cell.inner_text()
            assert not loc('#error').inner_text()
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            assert '40.080195' not in loc('#result').inner_text()

        for width in (320, 390, 1024):
            page.set_viewport_size({'width':width, 'height':840})
            for button, key in [('#lap', 'west51'), ('#no-lap', 'timing')]:
                loc(button).click()
                assert loc('#images img').evaluate('el=>el.naturalWidth')==260
                assert loc('#planned').get_attribute('aria-pressed')=='true'
                for target, name in [('#extra','buffer'), ('#planned','markers')]:
                    loc(target).click()
                    assert loc(target).get_attribute('aria-pressed')=='true'
                    check(*(report[key][g][name] for g in ('control', 'map')))
                    assert loc('#result').inner_text().count('与第 1 圈重合')==2
        upload('field', run/'map.fit')
        loc('#result table').wait_for()
        assert not loc('#marks, #images img, #plot *').count()
        assert loc('#markerDemo').is_hidden()
        upload('markers', folder/'markers.gpx')
        expected = report['timing']
        check(expected['map']['markers'])
        upload('stock', run/'control.fit')
        check(*(expected[g]['markers'] for g in ('control','map')))
        upload('markers', folder/'buffer.gpx')
        check(*(expected[g]['buffer'] for g in ('control','map')))
        loc('#removeMarkers').click()
        loc('#result table').wait_for()
        assert not loc('#marks').count()
        assert loc('#result').inner_text().count('与第 1 圈重合')==2

        point = '<trkpt lat="35" lon="100"/>'
        for data in ('<', '<gpx/>', '<gpx><trkseg/><trkseg/></gpx>', '<!DOCTYPE gpx><gpx/>',
                     f'<gpx><trkseg>{point}</trkseg></gpx>',
                     f'<gpx><trkseg>{point}<trkpt/>{point}</trkseg></gpx>',
                     f'<gpx><trkseg>{point}<trkpt lat="91" lon="10"/>{point}</trkseg></gpx>'):
            loc('#markers').set_input_files(dict(name='bad.gpx', mimeType='application/gpx+xml',
                                                 buffer=data.encode()))
            loc('#error').wait_for()
            assert not loc('#result').inner_text()
        loc('#clear').click()
        assert not loc('#error').inner_text()
        limits = page.evaluate("""() => {
            const pos = m=>[0,m/6371000*2**31/Math.PI];
            return markDistances([pos(0),pos(0)],null,pos(29.996),pos(30.004),undefined);
        }""")
        assert limits==[None,dict(m=30,outside=False),dict(m=30,outside=True),None]
        if long:
            for name in ('first','last'):
                loc('#clear').click()
                fit = long/name/'synthetic.fit'
                ref = fit.with_suffix('.gpx')
                upload('markers', ref)
                expect(loc('#result')).to_contain_text('已读取起终点标记')
                upload('field', fit)
                check(readings(fit, ref))
                text = loc('#result').inner_text()
                assert ('与第 1 圈重合' in text)==(name=='first')
                assert '10:00:00' in text and '36001' in text
        assert not errors, errors
        assert not requests, requests
        browser.close()
    print('通过离线双组标记对照、窄屏、本机文件、异常输入及未舍入门槛核查')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('run',type=Path)
    parser.add_argument('--long',type=Path)
    verify(**vars(parser.parse_args()))
