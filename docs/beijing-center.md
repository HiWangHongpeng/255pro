# 北京中心城区二米图

这个版本用于北京城区试跑。全市图仍为每像素约 4 米，进入中心城区后自动切换到每像素约 2 米。个人 Beta 文件 **FR255-BJ-Center-Beta.iq** 约 86.80 MB，面向普通版 fr255，清单最低固件 25.02。按[无数据线安装说明](wireless-install.md)更新同一个测试应用，原厂运动中添加整页字段 **FR255 Pro BJ**，无需导入 GPX。适合看清公园步道、并行辅路和小路。若需要看更远的路口，可以继续用[固定四米版本](beijing-labels.md)。有预设路线、偏航提醒和爬坡规划的版本见[路线导航](beijing-west51.md)。

## 地图怎么看

|项目|中心城内层|全市外层|
|---|---:|---:|
|表盘横跨距离|约 520 米|约 1.04 公里|
|50 像素比例尺|100 m|200 m|
|原始图块|99 张|1,947 张|
|等高距|20 米|20 米|

两层地图均北向上，使用 WGS84。看底部的比例尺就能判断当前层级。步道等小路为浅绿色，普通道路为灰白色，主干道为橙色，蓝色为水域，棕色为等高线。红点是当前位置，青色点是本字段最近的位置。切换比例尺时清空青点，避免把一层的位置画到另一层。字段仅读取原厂定位和计时，未向 FIT 写入记录。原厂记录完整性仍需实测。

- 以东经 116.3975°、北纬 39.916° 为中心，按 11 列 × 9 行绘制约 16.90 × 13.82 公里的矩形，覆盖东城、西城和朝阳等区的部分地区。内层没有覆盖北京全部城区。
- 进入内层需要离四边都至少 155 像素，约 310 米。离最近边缘不足 131 像素，约 262 米，退回全市图。中间 48 米保留上一层，减轻边界附近定位漂移引起的反复切图。内层缺块时回退到底图，直到本次字段重置。
- 手机离线预览 **FR255-BJ-Center.html** 仅包含中心城和周边部分四米图块。可以输入 WGS84 经度、纬度，拖动圆形地图、切换示例地点或点“四米图对照”。滑动时间轴可以观察两次切换。网页使用原始图块和模拟位置，切换按计划输入推算。网页操作不会改变手表设置。
- 手表自由看图字段自动跟随和切换比例尺。独立看图应用的按键缩放和平移未接入此字段。

## 多放 99 张图改善了什么

普通版 FR255 的本次编译上限为 2,047 张位图，计入图标后正好用满。对[标注版底图](beijing-labels.md)的 1,947 个 PNG 逐个核对文件摘要，全部相同。11,115 处海拔数字中没有一个锚点落在二米图范围内。新层从相同 OSM 和 Skadi 高程数据重新绘制。提高网格分辨率不能提高 GPS 定位或者高程测量精度。

[对照统计](measurements/beijing/center/detail.json)只计算两端都能从外层进入二米图的相邻 OSM 节点。跳过坐标完全重复的节点，不跨越图外路段连接相邻点。这里的重合指两个位置投影后位于同一像素，不能直接换算成消失的道路条数。

|分类|相邻对数|四米图重合|二米图重合|新增可分辨|新出现重合|
|---|---:|---:|---:|---:|---:|
|步道、自行车道等|39,622|1,588（4.01%）|297（0.75%）|1,387|96|
|其他入选道路|75,265|2,636（3.50%）|810（1.08%）|2,039|213|

存在少数反向变化，因为切换图层时像素网格的原点和间距同时发生改变。新图层每块至少有 10,228 个道路像素。全市原图块统计见[构建报告](measurements/beijing/center/report.json)的 pixels，内层见对照统计的 inner_pixels。

## 模拟器验证

本次使用 Connect IQ SDK 9.3.1 编译，SDK 9.3.0 普通版 fr255 模拟器离线运行。测试用程序从个人 Beta 包中提取。IQ 为 86,798,243 字节，PRG 为 88,247,164 字节。IQ 比四米标注版多 3,182,057 字节，增幅约 3.8%。安装空间、运行时内存和 IQ 压缩包大小需要分别核对。IQ 的 SHA-256 为 `e0e0de19273ddc9a416b76241ed1a35072569e19a97c525a12ed89a8aa0bd388`。

### 北京地点抽样

|模拟器原尺寸画面|原四米标注版|中心城二米版|
|---|---|---|
|东城|![原东城](measurements/beijing/labels/sites/bj-00.png)|![新东城](measurements/beijing/center/sites/bj-00.png)|
|西城|![原西城](measurements/beijing/labels/sites/bj-01.png)|![新西城](measurements/beijing/center/sites/bj-01.png)|
|香山|![原香山](measurements/beijing/labels/sites/bj-16.png)|![新香山](measurements/beijing/center/sites/bj-16.png)|

[16 区、香山与中轴回放](measurements/beijing/center/sites/trial.json)中，18 处抽查均有定位红点，抽查区域可比像素全部与预期相符。东城、西城、朝阳及中轴样点显示 100 m 比例尺，其他 14 处显示 200 m。96 秒共 384 次[状态栏采样](measurements/beijing/center/sites/status.png)，最高 120.3 kB。启动四秒后未发现红点消失。

地点抽样每五秒跳到下个区域。末段从第 85 秒起保持同一输入位置，计时内 FIT 第 86 秒到第 96 秒之间间隔 10 秒。摘要终点与末圈终点相差约 2.74 公里，摘要坐标与首圈终点相同。该试验仅验证地理覆盖，跳点会触发自动圈，不能据此评价运动里程。

### 连续步道回放

从制图用的 OSM [步道 496874403](https://www.openstreetmap.org/way/496874403) 第 300 米处开始，按每秒 6 米生成 200 秒模拟输入，高程取自同一批 Skadi。这里有真实路网几何和模拟时间轴，没有实地运动轨迹。三组都在第 13 秒手动分圈，第 26 秒暂停，第 35 秒恢复，第 200 秒停止并保存。对照组为只显示计时的字段。

|记录项目|纯计时字段|固定四米版|中心城二米版|
|---|---:|---:|---:|
|状态栏最高读数，每组 800 次|5.3 kB|115.0 kB|119.7 kB|
|计时有效区间内 FIT 定位数|76|75|78|
|两条定位记录最长间隔|5 秒|4 秒|4 秒|
|第 45 秒输入前后的定位间隔|4 秒|4 秒|4 秒|
|第 160 秒输入前后的定位间隔|1 秒|1 秒|1 秒|
|FIT 净计时|192.390 秒|192.393 秒|192.386 秒|
|FIT 里程|1,272.12 米|1,272.12 米|1,272.12 米|

|模拟器原图|切换前|切换后|
|---|---|---|
|离开二米区|![离开前](measurements/beijing/center/test/map-168.png)|![离开后](measurements/beijing/center/test/map-196.png)|
|返回二米区|![返回前](measurements/beijing/center/test/map-624.png)|![返回后](measurements/beijing/center/test/map-660.png)|

三组均成功保存 FIT，通过 CRC 和双解码检查。统计每次跨界前后的相邻 FIT 记录，仅比较同一计时段内、两端坐标能分别匹配唯一输入点的定位。两次切图附近，各组相邻记录分别对应输入第 41 到 45 秒、第 159 到 160 秒。第二次新版的 FIT 写入时刻为第 160 至 161 秒，另两组为第 159 至 160 秒。相邻间隔相同，写入时刻并不完全一致。

[两轮分圈与心率对照](beijing-summary.md)另测了不暂停、改变首次分圈时间和两次分圈的情况。

**仍未通过原厂记录完整性验收。** 三组末圈都结束在第 199 秒输入位置，活动摘要均指向首圈的第 12 秒输入位置，心率均无有效样本。模拟 FIT 里程均大于输入的 1,200 米。对照组也加载了字段，未测试无字段的真实原厂运动。安装容量、原厂同步、记录完整性、10 小时稳定性和电量仍需普通版真机验证。

[完整回放报告](measurements/beijing/center/test/report.json)与[逐帧记录](measurements/beijing/center/test/map-frames.json)可复查切换位置。启动四秒后两版各有 784 帧。先在完整输入序列中按底图图案匹配，排除定位点和青色轨迹干扰，再检查中心红点。新版 325 帧使用二米图，459 帧使用四米图，所有帧均能匹配。比例尺文字图案分别与东城的 100 m、香山的 200 m 样本一致。

第 45 秒输入后 616 毫秒首次看到四米图，第 160 秒输入后 358 毫秒首次看到二米图。排除起止和暂停前后时段，两个版本各匹配 182 个输入时刻。计划输入到首次匹配画面的 P95 分别为原版 873 毫秒、新版 615 毫秒。该指标包含模拟器调度及每秒四次的截图采样误差。单次回放无法判定速度提升，真机还需测量有效定位送达至显示的时延。内存最高读数也是采样值，可能遗漏瞬时峰值。

## 本地复现

按[北京底图构建](beijing.md#本地重建)配置签名、SDK 和设备包。建议为 Java 分配充分的编译内存，本次使用 14 GiB 堆，和手表运行内存分开计算。已有旧版构建时应先核对数据来源，在新目录重建可避免混用。

```bash
python -m tools.beijing_build center --download --export
python -m tools.beijing_build labels --reuse --export
python -m tools.center_detail build/bj-center build/bj-labels build/beijing/beijing.osm.pbf build/detail.json
```

上面会下载或使用已有缓存，从四米等高线开始生成标注底图，再生成中心城区图层。第二条命令只在需要旧版做对照时执行。OSM 定期更新，使用新批次时结果可能不同。

以下为新建回放。先按[测试准备](beijing.md#回放和复核)安装依赖和准备纯计时程序。两个城市版都需从对应 IQ 提取 field.prg，测试脚本会复核程序。CPU 紧张时建议分开运行地点抽样与连续移动对照。

```bash
python -c "from pathlib import Path; from tools.label_trial import compare_programs; compare_programs(Path('build/bj-center'), Path('build/bj-labels'))"
bash tests/beijing_sim.sh build/bj-center sites
bash tests/west_sim.sh build/bj-center build/bj-labels build/beijing/beijing.osm.pbf build/control.prg --center
```

若只需复核已保存的记录，把 **FR255-BJ-Center-Review.zip** 解压到新检出的仓库根目录。将新版和原四米标注版两个安装包放到项目根目录。两层相同的 PNG 仅保存一份，先在本地复制到新版目录。

```bash
cp build/bj-labels/tiles/b*.png build/bj-center/tiles/
cp FR255-BJ-Center-Beta.iq build/bj-center/FR255-Pro-BJ-Beta.iq
cp FR255-BJ-Labels-Beta.iq build/bj-labels/FR255-Pro-BJ-Beta.iq
```

两种流程都可以使用以下命令。第一条会核对两份 IQ 中的程序并在需要时提取 PRG。手机预览复用固定步道回放文件，最后一步需要 Playwright 和 Chromium。

```bash
python -m tools.center_review build/bj-center build/bj-labels build/beijing/beijing.osm.pbf build/check-center
python -m tools.beijing_trial build/bj-center/run --review build/check-sites
python -m tools.center_preview build/bj-center build/center.html
PYTHONPATH=. python tests/center_preview_browser.py build/center.html build/bj-center
```

地图 © [OpenStreetMap 贡献者](https://www.openstreetmap.org/copyright)，ODbL 1.0，Geofabrik 北京提取。高程来自 [AWS Terrain Tiles Skadi](https://registry.opendata.aws/terrain-tiles/)。步道仅作制图验证，未核实通行权限、入口与路况，请勿据此安排出行。
