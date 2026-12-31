# 北京西山 51 公里离线地图测试

[后续高频采样](beijing-timing.md)在同一全市安装包中再次看到首轮缺少的十个位置，另用诊断版区分回调和渲染时间。

在城区看图可选 [FR255-BJ-20m-Beta.iq](beijing-relief.md)，约 82.88 MB，活动里选择 FR255 Pro BJ。想同时测试西山长路线，可选下表第一行。两份路线版在原厂运动里都选 **FR255 Pro**，使用单字段整页。一次只装一个版本。[无数据线安装说明](wireless-install.md)适用于三者。

|个人 Beta 文件|覆盖|IQ 字节|字段 PRG 字节|
|---|---|---:|---:|
|FR255-BJ-20m-West51-Beta.iq|全市底图 + 西山路线|82,933,668|84,466,572|
|FR255-BJ-West51-Beta.iq|仅路线两侧各 250 米|392,734|735,740|

全市版在首次匹配路线前可自由看图，使用 1,947 块北京位图、约 4 米/像素和 20 米等高距。路线版使用 598 块矢量数据。两者共用同一组导航点和爬坡计划。文件体积包含全部地图，字段按当前视野加载。大包安装还受设备剩余空间、商店和同步流程影响。官方 SDK 9.3.1 已生成针对普通版 fr255、最低固件 25.02 的数据字段，签名公钥和应用 ID 与原有个人 Beta 相同。未向 Garmin 提交，尚无真机安装结论。

## 为什么换掉 13 MB 底图

原 13.03 MB 版本在同一像素中合并了较多相邻路网节点。打开 FR255-BJ-13-vs-83.html 可在北京 16 个区、香山和中轴查看两份自由看图版的模拟器截屏，点「对齐地图范围」放大标准版中心区域。两边位置相同，像素取整可能有细微偏差。标准版视野宽约 3.12 公里，新版约 1.04 公里。两组 18 点回放的最高内存读数分别为 114.8 和 115.0 kB。

按[同一份 OSM 路网的节点统计](beijing-full.md#为什么可以继续增加细节)，步道等相邻节点落在同一像素的比例由 14.20% 降至 1.52%，其余入选道路由 9.12% 降至 1.06%。这个指标只衡量路段方向的保留程度。四米版从 40 米加密至 20 米等高距时另有[道路和水系像素复核](beijing-relief.md)。可在仓库运行 `python -m tools.beijing_scale build/scale.html` 重建比较页，再用 `PYTHONPATH=. python tests/scale_browser.py build/scale.html` 测试。

## 无需手表的操作预览

用支持本地脚本的浏览器打开 FR255-BJ-West51.html，拖动里程条或点海拔剖面，可查看当前估计坡度、剩余爬升和下一坡距离。下拉框可以直达 23 个坡段。33.2 公里按钮跳到密集换图的路段，50 公里按钮跳到末段。拖图时红点表示预览中心，点击「回到路线」可重新跟随里程。网页只嵌入沿线附近的北京底图，完整城区预览用 FR255-BJ-20m-Map.html。缩放和平移为网页操作，数据字段自动跟随。已在断网 Chromium 中验证 320、390 和 1024 像素三种宽度。

## 线路来源与限制

**这是从真实 OSM 道路规划的制图样本。没有实地轨迹和通行核实，请勿据此出行。** 原有西山三峰连续样本只有 16.39 公里。本次在固定的北京路网里另选一条连续路径。按 [64 段起终节点](../tools/west51.json) 逐段提取，不跨断口直连。共 60 条不同道路，含 39 条小径、8 条台阶、7 条车辙路和 6 条步道。经过访问标记筛选，节点无重复。地图可能缺少封闭、施工、难度和防火管制信息。

- [原始节点检查](measurements/beijing/west51/route.json)得到 2,589 个点，球面距离 51,224.74 米，最长相邻点间距 127.91 米。制图局部投影里程 51,283.7 米，网页与手表采用后者。导航保留所有节点，按原始里程复核整数坐标，最大偏差 0.6931 米。
- [走廊包](measurements/beijing/west51/small.json)核对 16,681 个位置，覆盖路线两侧各 250 米。522 个可检查路口附近的 1,645 段均保留。211 处高程标注按空间选择显示。[全市合并包](measurements/beijing/west51/city.json)复用同一批 OSM 和高程输入，底图另按完整外接框检查。
- 约每 25 米采样一次 Skadi，2,053 处高程经五点三角平滑后约 159 至 1,283 米，累计上升从原始 4,475 米降至 3,972 米。预计剩余爬升在四分之一、半程、四分之三处分别为 2,629、1,852、540 米。GPX 本身没有高程，同源 DEM 无法独立验证这些数值。

## 模拟器全程回归

[Connect IQ SDK 9.3.0 测试日志](measurements/beijing/west51/navigation.txt)中，Data Field 通过 20 项，Watch App 通过 15 项。每个入口在西山路线小包资源上分别完成以下检查。

- 以 10 小时逻辑时间运行 36,001 个位置，两个坐标轴各加振幅 6 米的周期扰动。导航页键计数 306 次，含首次加载。无偏航误报、未决进度或超过 150 米的进度跳变，最大进度差 27.38 米。前方指示点与约 50 秒后参考位置有 31,461 次可比较，136 次相差超过 10 米，最大 22.90 米。
- 路线分成十段，每段挑选一个与邻近山径隔离的位置，以每秒 3 米偏离至 72 米再返回。10 处均在持续超界 15 秒后提醒、返回 10 秒后确认。测试还覆盖失锁后重新计时。这些人工构造位置避开了邻近支路，不能外推至真实山路偏航识别率。
- 逐点画图三轮共 7,767 帧。开启测试的模拟器提供约 8 MiB 堆，仅用来核对功能。逻辑时钟没有实际运行十小时，不能用于评估耗电和普通字段内存。

## 常规字段与原厂记录对照

三台断网 SDK 9.3.0 模拟器起播相差 1 毫秒，各回放 200 秒。沿规划线以合成速度 5 米/秒移动，输入 GPS 每秒一个位置，附 Skadi 海拔。第 100 秒手动分圈，末尾停止并保存。地图字段直接取自 IQ 中的 PRG。纯计时字段为对照，模拟器仍运行 Connect IQ。未取得真机完全移除字段的原厂基线。

|程序|规划里程范围|最高状态栏读数|计时内定位数|FIT 记录距离|分圈后定位数|末圈与摘要终点相距|
|---|---|---:|---:|---:|---:|---:|
|全市加西山|33.2–34.2 km|174.5 kB|75|1,232.15 m|32|458.13 m|
|纯计时|33.2–34.2 km|5.3 kB|73|1,226.18 m|31|453.53 m|
|仅西山路线|49.6–50.6 km|116.1 kB|93|1,170.43 m|43|425.04 m|

[活动和显示报告](measurements/beijing/west51/report.json) · [内存图样](measurements/beijing/west51/status.png) · [2,400 次采样](measurements/beijing/west51/samples.json)。按模拟器显示保留 kB，分母 252.4 kB。每秒四次，未捕捉到的瞬时峰值未知。小包使用不同路段，不可直接将两组差值解释成底图的内存开销。

三份 FIT 都通过 CRC 和双解码，最长连续定位间隔 4 秒。全市组含纯计时的全部 73 个定位，另有第 0 和 200 秒的输入点。三份活动都在第 99 秒的输入位置结束首圈并继续记录，末圈终点对应第 199 或 200 秒，**活动摘要终点却都对应第 99 秒**。没有有效心率。每组规划长度仅 1 公里，FIT 距离均偏大。全市组输入海拔 823.34 至 942.26 米，记录为 −353.4 至 −329.6 米。详见此前[里程](beijing-axes.md)和[海拔](beijing-height.md)复核。不能据此判定原厂记录完整、海拔可信或能正常同步。

|全市版第 97 秒换图|第 150 秒换图|第 153 秒换图|小包约 50 公里|
|---|---|---|---|
|![换图](measurements/beijing/west51/change-389.png)|![换图](measurements/beijing/west51/change-605.png)|![换图](measurements/beijing/west51/change-617.png)|![50 公里](measurements/beijing/west51/small-328.png)|

全市版首次采样未见定位红点，之后均有。两份地图在起播四秒后均持续显示路线，未检测到偏航、返回或暂停标题。[原始匹配](measurements/beijing/west51/original/frames.json)只认出 784 帧中的 528 帧。复看第 340、480 帧可见橙色 940 米标注覆盖了参考底图。复核器依据文字边缘独有的两种颜色剔除其周围各 6 个像素，保留 90% 匹配阈值，未改安装包或原截图。[复核后](measurements/beijing/west51/frames.json)全部 784 帧的可比较区域匹配，原先认出的输入秒均未改变。输入第 21、97、150、153 秒的换图都出现，次序正确。

**画面能识别不代表每个输入点都显示过。** 去掉开头四秒及最后两秒，在 194 个唯一像素位置中看到 184 个。第 114、117、122、125、128、131、133、138、145、157 秒的输入没有对应画面，其中第 122、133、145 秒同时出现在两份 FIT。已出现的 184 个点从计划输入到首次采样的时差为 124 至 1,524 毫秒。按最近秩计算，至少要有 185 个可观测点才能报告全体 P95，本次留空。计划输入时钟也不能代替真机 GPS 回调时间。

## 如何复现

依赖见[北京 20 米版](beijing-relief.md)及[模拟活动复核](beijing-height.md)。在干净的工作副本解压 FR255-BJ-20m-Source.zip 到项目根目录，取得 build/bj-relief 和 build/beijing。另将 FR255-BJ-West51-HGT.zip 解压到项目根目录，还原四个 Skadi 高程源文件。将 FR255-BJ-West51-Source.zip 解压到 build/west-input，内含裁剪后的 DEM、OSM、GPX 和 SHA256SUMS。只复测导航逻辑时仅需最后这份数据。

```bash
(cd build/west-input && sha256sum -c SHA256SUMS)
bash tests/west_navigation.sh build/west-input
python -m tools.west51 build/west.gpx
cmp build/west.gpx build/west-input/west.gpx
# 先按无线安装说明配置自己的 CIQ_BETA_ID 和 CIQ_KEY
python prepare.py build/west.gpx --offline --beta --beijing --interval 20 --output build/west-small
python prepare.py build/west.gpx --offline --beta --basemap build/bj-relief --output build/west-city
city=$(echo build/west-city/FR255-*)
small=$(echo build/west-small/FR255-*)
python -m tools.west_viewer build/bj-relief build/west.gpx build/west-input/dem.npz "$city/report.json" build/west.html
PYTHONPATH=. python tests/west_browser.py build/west.html
bash tools/control-build.sh
bash tests/west_sim.sh "$city" "$small" build/west.gpx build/control.prg
python -m tools.west_review "$city" "$small" build/west.gpx build/bj-relief build/west-review
```

使用新输出目录。冒烟测试与实时时钟回放均在断网的 SDK 镜像中执行。本次三个实例先启动 Xvfb，再拷入安装包内的 PRG。复测脚本包含容器的创建和清理。页面测试需要 Chromium 与 Python Playwright。若模拟器状态栏出现未收录图案，复核命令会保留 status.png 和 samples.json 并提示人工确认。不能将未识别样本当作 0。

地图数据 © [OpenStreetMap 贡献者](https://www.openstreetmap.org/copyright)，ODbL 1.0，由 [Geofabrik](https://download.geofabrik.de/asia/china/beijing.html) 提取。高程来自 [AWS Terrain Tiles Skadi](https://registry.opendata.aws/terrain-tiles/)，参见[原始数据署名](https://github.com/tilezen/joerd/blob/master/docs/attribution.md)。
