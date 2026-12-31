# 北京全市四米版

可选[20 米等高线与本机 GPX 预览](beijing-relief.md)，下文保留 40 米版的测试结果。

另有[北京全市四米底图与 GPX 合并版](beijing-combined.md)，可在同一字段自由看图和沿指定路线导航。下文说明单独的全市版。

## 选择地图

全市四米版为普通版 FR255 的原厂活动数据字段，使用 WGS84。城区和外围统一为约 4 米/像素，表盘横跨约 1.04 公里，200 米比例尺长 50 像素。北向上、自动跟随，近期位置用青点显示。没有手动缩放、平移、路名、GPX 路线导航或偏航告警。GPX 路线与爬坡功能请参阅[项目首页](../README.md)。测试时另备可靠的导航手段。

[原来的三版](beijing.md)仍有用途。城区增强版沿用中心城区详图并提供较宽的外围视野。标准版在整个北京显示约 3.12 公里宽的视野。精简版用于测试小容量安装。四个版本共用一个 Beta 标识，同一设备选其一。

## 为什么可以继续增加细节

标准版和全市四米版的 1,947 个图块编号完全一致。把每块边长从 256 增到 768 像素，单块覆盖仍约 3.072 公里见方。重新从路网和高程制图后，每块保留原来九倍的像素。资源个数仍低于本次 SDK 对 FR255 报告的 2,047 张位图上限，图标另计一张。单张位图的解码代价、设备容量、商店包体限制和字段内存预算都需要单独验证。

[原图报告](measurements/beijing/standard/report.json)和[全市四米版报告](measurements/beijing/full/report.json)使用相同的提取边界、OSM 文件、九块 HGT 高程数据及 40 米等高距。约 4 米描述制图网格，不能据此推断定位或 DEM 的精度。较平坦的地方可能没有等高线。公园、水域和道路沿用[原始数据筛选规则](beijing.md#数据来源)，并非每条路或每个入口都已收录。

|整份北京提取文件|相邻节点对|标准版重合|城区增强版重合|全市四米版重合|
|---|---:|---:|---:|---:|
|步道、小径、台阶、骑行道、马道及机耕道|1,405,284|14.20%|10.92%|1.52%|
|其余入选道路|1,298,983|9.12%|6.09%|1.06%|

[统计明细](measurements/beijing/full/detail.json)按 OSM 的同一条线中坐标不同的相邻节点计数。两端取整到同一像素时无法保留这一段的方向。增强版仅在两端都能进入城区图层时采用城区网格。此指标没有按长度加权，也未统计路段遮挡或实际可通行率。此前只在城区测得的 21.37% 与 4.62% 使用了不同的样本范围。

全市四米网格为 46,848 × 47,616 像素。旧轨迹索引给横坐标留了 15 位，在平谷等地会越界。现在横纵坐标各占 16 位，读回时分别掩码，避免带符号右移影响结果。轨迹点只用于本字段显示，原厂 FIT 由手表系统负责。

## 矢量路线的两次失败

在同一份原始数据上生成了 16,696 个约 1.02 公里见方的地理分块。每条折线使用一个图层字节、一个点数字节、四个边界字节和成对的块内横纵坐标字节，按需从 JSON 资源中解码 Base64。跨块时共用交点。山地等高线容差为 0.65 像素，公园和水域只保留边线。单独的试验程序在运动开始前就退出，未取得有效的活动记录。

|SDK 9.3.1 模拟器试验|结果|
|---|---|
|[拆成 5,434 页](measurements/beijing/vector/small-pages.json)，每页最多 7,600 个字符|两台模拟器在初次访问资源索引时遇到[内存不足](measurements/beijing/vector/oom.txt)。调试信息首帧为 Rez 初始化。|
|[合并成 1,276 页](measurements/beijing/vector/combined.json)，每页最多 20,000 个字符|编译器报告 1,160 条超过 8 KB 的序列化资源警告。两台模拟器均进入绘制，随后触发[执行超时](measurements/beijing/vector/watchdog.txt)，栈顶为 paintTile 折线循环。|

这说明单纯减少位图数仍可能遇到内存和绘制时间限制。实验日志每组保存一份，两台的同组日志内容相同。超时与内存耗尽无法依靠地图的一般异常处理保证恢复。全市四米版使用电脑预绘的位图。只在 tests 目录保留矢量字段，正常打包不会引入。不要把复现故障的程序装上手表。

## 模拟器结果

最终 IQ 文件 57,033,834 字节，解出的 PRG 为 58,909,580 字节。已检查签名文件存在、产品编号 006-B3992-00、最低固件 25.02，并核对两组实际载入的程序与 IQ 内的程序一致。详细校验值见回放记录。尚未向 Garmin 上传，不能据此认定商店或设备支持这一大小的包。

|普通版 FR255 模拟器，断网|屏幕复核|内存最高采样|计时内定位数|定位最长间隔|
|---|---|---:|---:|---:|
|[16 区、香山和中轴](measurements/beijing/full/trial.json)|18 处均显示红点，道路抽样匹配率均为 1.0|115.0 kB|35|10 秒|
|[连续跨块及平谷](measurements/beijing/full/crossing/trial.json)|3 个静态点和跨块 200 帧全部匹配，平谷轨迹可见|115.0 kB|25|7 秒|

|密云 · 郊区路网|中轴附近 · 四块交界|平谷 · 东部轨迹|
|---|---|---|
|![密云](measurements/beijing/full/bj-14.png)|![跨块](measurements/beijing/full/crossing/cross-196.png)|![平谷](measurements/beijing/full/crossing/pinggu.png)|

每组各 96 秒，每秒采四帧，启动 4 秒后各 368 帧均有红点。合计 768 次状态栏内存采样，读数最高为 115.0 kB，可能漏掉瞬时峰值。连续移动段以每秒 3 米向东，在第 25 至 75 秒反查屏幕图案，横向走过 −18 至 +20 共 39 个像素位置，无倒退。最后一段在平谷以每秒 4 米模拟移动，第 92 秒红点左侧有 43 个青色轨迹像素。跨地点跳跃使用合成 GPX，现场不可沿输入线行进。

第二组回放首次准备时活动窗口发生偏移，未成功选择文件。移动窗口并重新选择数据源后才开始计时。复核中有两个静态点恰在半像素附近。直接以输入经纬度取整时，参考图与屏幕相差 1 像素。核对 FIT 记录后，按模拟器截断为 semicircle 整数、手表加 0.5 后转单精度再向下取整的顺序重算，两个点都精确匹配。未平移截图或降低评分阈值。该坐标处理只用于模拟回放的参考图。

两份 FIT 均保存成功，CRC 与两套解码器时序一致，均含一次手动分圈、暂停、恢复。计时内超过 5 秒的定位间隔分别有 2 次和 8 次。两份活动摘要的终点都与首圈终点重合，距末条定位分别为 2.74 和 66.45 公里，末圈终点均与末条定位一致。跳点会放大距离差，不能据此估算真实运动误差。未记录有效心率。结合[此前纯计时字段的对照](beijing-pair.md)，原厂记录完整性仍须在真机、相同路线、有无字段的条件下对比。定位显示 P95、掉电、同步及连续十小时稳定性未验收。

后续[连续四分钟分圈实验](beijing-mile.md)去除了跨区跳点和暂停。自动分圈及手动分圈均复现摘要终点停在首圈的现象，末圈仍有定位。

## 复现制图与回放

在仓库根目录执行。依照[基础版说明](beijing.md#本地重建)安装依赖，设置 CIQ_KEY 和 CIQ_BETA_ID。使用 SDK 9.3.1 和普通版 fr255 设备包。这次云端导出使用 14 GiB 的 Java 堆上限，预留足够的编译时间和磁盘空间。制图和组装阶段的工作站内存占用与手表字段的运行内存无关。

```bash
export JAVA_TOOL_OPTIONS="-Xmx14g"
python -m tools.beijing_build full --download --export
python -m tools.beijing_resources build/bj-full
python -m tools.beijing_detail build/beijing/beijing.osm.pbf --full
python -m tools.beijing_viewer build/bj-full build/Beijing.html
python -m tools.beijing_report build/comparison.html --compare-full
python -m pip install libarchive-c==5.3 garmin-fit-sdk==21.225.0 fit-tool==0.10.0
bash tests/beijing_sim.sh build/bj-full sites
python -m tools.beijing_trial build/bj-full/run --review build/full-sites
bash tests/beijing_sim.sh build/bj-full full
python -m tools.beijing_trial build/bj-full/full --scenario full --review build/full-move
```

已有地图时可用 --reuse 重新导出，避免重绘。回放需 Docker 及系统 libarchive，每次使用新的回放目录。状态栏新字形需要人工复核。模拟 FIT 和跳点 GPX 仅供软件测试，不用于出行、训练记录或上传同步。

预览页自带地图，使用坐标或抽样点定位，拖动平移，按钮或滚轮缩放。圆框按普通版 260 像素直径绘制，红点标出当前预览中心，不读取设备 GPS。较大的 HTML 需使用支持脚本的浏览器打开，系统文件预览可能无法交互。可选的无网络测试需要 Python Playwright 和 Chromium。

```bash
PYTHONPATH=. python tests/beijing_viewer_browser.py build/Beijing.html build/bj-full
```

如需复查矢量超时，仅在隔离模拟器环境使用以下命令。实验使用临时签名和单独的应用 ID。

```bash
python -m pip install shapely==2.2.0
python -m tools.beijing_vector build/bj-vector
bash tests/beijing_vector_build.sh build/bj-vector
```

地图 © [OpenStreetMap 贡献者](https://www.openstreetmap.org/copyright)，ODbL，提取自 [Geofabrik 北京](https://download.geofabrik.de/asia/china/beijing.html)。高程为 [AWS Terrain Tiles Skadi](https://registry.opendata.aws/terrain-tiles/)。
