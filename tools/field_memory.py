"""复核 SDK 模拟器状态栏采样。仅接受与已读样本逐像素一致的图案。"""
from collections import Counter
import json
from pathlib import Path

from PIL import Image

from bundle import digest
from tools.stop_trial import capture_summary

# 每张 PNG 的每行 190×26 像素，数值来自对照图逐行人工复核，分母均为 252.4 kB。
SHEETS = (
    ('beijing/center/sites/status.png','1d461f229f499adb8e18b64444162e589bfda683fe4dfab478ce9fb453aad53a',
     (119.7,119.4,120.3)),
    ('beijing/route-labels/status-first.png','0279c1d550fb3a33baa9ee3bc226fb24aabdc2af808414160ec9ad64b4a8dad9',
     (5.3,112.4,114.0,115.4,115.1,113.8,113.7,113.0,114.9,113.6,114.5,116.2,117.5,117.3,116.0,115.9,115.2,117.0,115.7)),
    ('beijing/timing/status.png','2e9c931cb5dc81b31654afce83eaef5ecee5ccb18fb679ef498300b5bb8de6c4',
     (5.3, 172.1, 174.1, 174.4, 174.5, 174.2, 174.0, 173.9, 173.2, 173.4, 173.5, 173.8, 173.7, 70.7, 72.7, 73.0, 73.1, 72.8, 72.6, 72.5, 71.8, 71.9, 72.0, 72.1, 72.4, 72.3)),
    ('beijing/west51/status.png','40c88350e5f2e09003ff3bb93042cf3250452c7e4699c3165043ff15d45d14d9',
     (5.3, 172.1, 174.1, 174.4, 174.5, 174.2, 174.0, 173.9, 173.2, 173.4, 173.5, 173.8, 173.7, 112.4, 115.1, 116.1, 115.7, 114.4, 115.3, 114.9, 113.9, 115.2, 115.5, 114.5, 114.0, 113.7)),
    ('beijing/relief/combined/status.png','2e014deac538185bb329bf8e5875ee63ab12157bc5827da40dcf6a560858371f',
     (5.3, 139.6, 139.7, 139.9, 140.7, 141.1, 141.3, 141.2, 142.3, 142.9)),
    ('beijing/relief/xishan/status.png','959cb2f439df72549cf9b0e2e7cdd8e34de6f8bb1cd3046f08ca0f95273a5e3d',
     (52.7, 57.6, 57.5)),
    ('beijing/relief/hk/status.png','d5e41e1577f0d76d2bc52b9242e9422ec6bd20d86c99b59f16df9e0b0f4ad2dc',
     (112.5, 114.8, 116.1)),
    ('beijing/combined/ring/status.png','23aa8467b6800013a4cd43b77af3f6edffeb003d9f93b66f3097225bbe904513',
     (5.3, 130.6, 131.7, 132.0, 132.6, 132.5, 131.9)),
    ('beijing/combined/xishan/status.png','e5b50e5fcb560f78b2da4cabe14df1e08c5f0d841a186d41c8e2d2e5aad8c897',
     (5.3, 139.0, 139.2, 139.4, 140.2, 140.5, 140.7, 140.6, 141.7, 142.3)),
    ('beijing/routes/ring/status.png','ea37a7f4ea33865e981338a83a74415ee32127856561d8296848733355141fd3',
     (36.7, 39.4, 41.0, 40.0)),
    ('beijing/routes/xishan/status.png','262e2f817a3d47da7cb175b264f127164f1f93e64c6488bcf76aef89262710f2',
     (52.5, 57.4)),
    ('beijing/routes/hk/status.png','c6aa376da540bc2e06d780f0f2d14f4a7733742377cc01f4d54a7f3b9b1b9651',
     (111.7, 114.0, 115.3)),
    ('beijing/full/status.png','1be3807c86e312fae2d91045eb1e16e92598f96a92e986be7a8577886aaec02f',
     (115.0,114.4,114.0)),
    ('beijing/lite/status.png','efcc4c4d3b790f2247f7ff1e018e0b00bef2a9d6e5e8be9da64271755c146eab',
     (38.9,39.6,39.0)),
    ('beijing/standard/status.png','69620e1d91e4372bf9f909744e4f77a46b4ec4e5b4ef3fc8d9f83b6145d0fd93',
     (114.0,114.8)),
    ('crossing/status.png', '5231c2616c7a360ddc78f3ab3924343ce3582fd1d81a66f35ed3d896c5c63484',
     (116.3,117.2,118.6,119.1,120.5,118.1,117.6,118.2,117.8,118.5,
      117.3,118.0,117.4,118.4,117.9,117.5,118.3,116.8,117.1,117.0,
      119.8,118.8,119.0,117.7,119.9,119.4,118.7,121.0,120.3,120.1,
      119.5,119.2,120.4,118.9,116.9,116.7,121.3,119.6,116.6)),
    ('write/status.png','767db86ec68efed6ac1ddb40e9a84e3a84d6ea6e0e28cf15b2b7432c76368a9e',
     (119.1,120.8,122.1,119.2,121.0,122.3)),
    ('counter/status.png','827f8a967bcdf9f489f06547c6f4da91e1ceebdedac57b901a746d018fc5e103',
     (116.2,118.0,119.3,119.2,121.0,122.3,5.3)),
    ('pulse/status.png', '4750647ee01e442e7802b9d79f193ef9c47bacb197e2886f2710bdda523d1d62',
     (116.2,118.0,119.3,119.2,118.1,119.8,121.1,5.3)),
    ('arrival/status-reference.png', '134ec83a1de0410d2b81b61de855a92e02eff7fda7d321bd770f018901d9d3c0',
     (115.7,116.6,118.2,118.6,118.0,118.9,118.5,118.1,117.1,118.8,119.0,
      117.9,118.4,117.4,117.7,116.0,5.3)),
    ('arrival/status.png', '64b0456df4cdee0c3ec0997738620a85603cc214b7fe91e1501f2aaf829ebdad',
     (115.8,116.6,118.2,118.6,118.0,119.0,119.2,118.5,117.2,118.8,118.7,
      117.5,118.1,117.7,116.1,5.3)),
    ('stop/55.png', '64641dab648d5785f25dc9e01fce42af76c4813f46306e9f97f5df42b7008caa',
     (113.1, 115.2, 115.8, 5.3)),
    ('speed/status.png', 'e4c4e07a0a8d6bb30bad20f11695d93c17d41933cd861f62652682f1d5071082',
     (113.1, 116.5, 116.8, 115.1, 115.8, 116.1, 114.9, 113.3, 113.2, 5.3)),
    ('ahead/status.png', '6c8f61198a5f6c57ff6de93ab4e186e0e779db1844181f27d388a36f5bfcb7bd',
     (114.0, 116.3, 117.6, 117.4, 115.7)),
    ('ram/status-reference.png', 'c9cf4ea3c610cbe26e3001af2c3dc27a4b65d2b7fcd9cf6feb5da0f56754289b',
     (115.1, 117.4, 118.7, 118.4, 116.8, 117.8, 117.6, 116.0,
      114.0, 116.3, 115.7, 116.7, 116.5, 114.9)),
    ('ram/status.png', '0e97e275c3539e73b9bf6df03ed6d990a33e3904a4e929d1a0ca7ae3f684c71f',
     (115.1, 117.4, 118.7, 118.6, 118.4, 116.8, 117.8, 117.6, 116.0, 115.9,
      114.0, 116.3, 115.7, 116.7, 116.5, 114.9)),
)


def templates():
    known = {}
    for name, expected, values in SHEETS:
        path = Path('docs/measurements')/name
        if digest(path) != expected:
            raise ValueError('内存读数对照图已改变，需重新人工核对')
        sheet = Image.open(path).convert('RGB')
        if sheet.size != (190, 26*len(values)):
            raise ValueError('内存对照图尺寸异常')
        for i, value in enumerate(values):
            pixels = sheet.crop((0, 26*i, 190, 26*(i+1))).tobytes()
            if known.setdefault(pixels, value) != value:
                raise ValueError('同一图案有两种读数')
    return known


def summarize(readings):
    if not readings:
        raise ValueError('缺少状态栏采样')
    counts = Counter(readings)
    return dict(samples=len(readings), unknown=counts[None],
                used_kB={str(k): counts[k] for k in sorted(v for v in counts if v is not None)},
                max_displayed_kB=None if None in counts else max(readings))


def measure(folder, names, seconds, output=None):
    known = templates()
    codes, tiles, series, results = {}, [], {}, {}
    for name in names:
        commands = [line.split() for line in (folder/f'{name}.ui').read_text().splitlines()]
        zero, = [int(row[1]) for row in commands if row[0] == 'play']
        stamps = [int(row[1])-zero for row in commands if row[0] == 'sample']
        times, strips = capture_summary(folder, name, seconds, times=stamps)
        rows, readings = [], []
        for t, strip in zip(times, strips, strict=True):
            pixels = strip.tobytes()
            code = codes.setdefault(pixels, len(codes))
            if code == len(tiles):
                tiles.append(strip)
            rows.append([t, code])
            readings.append(known.get(pixels))
        results[name] = summarize(readings)
        series[name] = rows
    if output is not None:
        output.mkdir(exist_ok=True, parents=True)
        sheet = Image.new('RGB', (190, 26*len(tiles)))
        for i, tile in enumerate(tiles):
            sheet.paste(tile, (0, 26*i))
        sheet.save(output/'status.png')
        data = dict(used_kB=[known.get(im.tobytes()) for im in tiles], series=series)
        (output/'samples.json').write_text(json.dumps(data)+'\n')
    return results
