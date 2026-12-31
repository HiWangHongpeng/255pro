# 西山 51 公里路线包的沿线海拔标注

**在北京城区自由试用请选[全市海拔标注版](beijing-labels.md)**。本页的 FR255-BJ-West51-Focus-Beta.iq 只覆盖西山规划路线左右各 250 米，适合检查等高线、方向箭头和路线进度。选择原厂活动中的整页数据字段 **FR255 Pro**。个人 Beta 与全市版共用应用 ID，只能选一份。[无数据线安装说明](wireless-install.md)

这条路线由真实 OSM 道路片段拼接，用于制图测试。未核实出入口、通行权限和路况，请勿据此安排出行。橙色数字是等高线海拔，单位为米。红点表示模拟位置，白色 UP 数值表示剩余爬升。

|同一段 GPS 输入|原路线包|沿线标注版|
|---|---|---|
|约 47.54 公里|![原路线包](measurements/beijing/route-labels/plain-180.png)|![优先沿线标注](measurements/beijing/route-labels/map-180.png)|
|约 47.93 公里|![原路线包](measurements/beijing/route-labels/plain-488.png)|![优先沿线标注](measurements/beijing/route-labels/map-488.png)|

## 哪些地方更容易看到海拔

[沿线复算和模拟器报告](measurements/beijing/route-labels/report.json)使用同一份 51,283.7 米 GPX、Skadi DEM 和 Geofabrik 北京提取路网。两版均为每像素约 4 米、20 米等高距。逐块比较 598 块共 30,777 条线段的坐标与类型，内容一致。沿线每 10 米抽样并加入终点，按原倍率 260 像素表盘计算数字是否进入显示范围，排除中心定位区域。以下数据是几何估算，未计入字体变化、运动信息遮盖及定位误差。

|指标|原路线包|沿线标注版|
|---|---:|---:|
|海拔标注数|211|325|
|沿线有数字的抽样位置|3,401 / 5,130|4,695 / 5,130|
|占比|66.3%|91.5%|
|41.68 至 49.76 公里内有数字的位置|531 / 809|795 / 809|
|最长连续无标注区间|24.16 至 25.73 公里|28.58 至 29.61 公里|
|个人 Beta 字节数|392,734|394,346|

共 1,308 处从无数字变为有数字，14 处相反。两版计算的是路线包的预绘位图。全市合并版用矢量覆盖层，像素取整顺序不同，[此前的 3,410 处候选](beijing-labels.md)仅适用于合并版。

选择规则在电脑上执行。取等高线段中点，按沿线能多覆盖多少个视野依次选点，同一图块最多一个，留出中心指针和相邻数字间距。按手表从上到下、从左到右的绘图顺序，允许字框伸入已画完的上方或左方相邻块。102 处预留区域跨块。对最终 PNG 复查每个 45 × 25 像素区域，未覆盖白色道路、绿色步道、青色路线或相邻数字。数字本身会遮住一小段等高线。对原始 DEM 做双线性插值，锚点绝对偏差 P95 为 3.13 米，最大 5.75 米。该值只检查同源制图一致性。

## 暂停页的读数

|修复前|修复后|
|---|---|
|![暂停遮挡](measurements/beijing/route-labels/before-pause.png)|![暂停时保留内存读数](measurements/beijing/route-labels/map-120.png)|

首轮回放中，暂停页的 RAM 框遮住了 400 米标注的一部分。逐像素比对发现 24 帧残缺。现在暂停时隐藏中心下方 4 像素及更低处的标注，给最高 24 像素的数字和内存框留足距离。恢复后沿用正常显示规则。

## 模拟器短测和原厂记录

Connect IQ SDK 9.3.0 普通版 fr255 模拟器，三实例分别加载纯计时字段、原路线包及沿线标注版。用同一段 GPX 从第 47.32 公里开始，速度为合成的每秒 5 米。第 13 秒分圈，26 秒暂停，35 秒恢复，132 秒停止。整个过程中视野跨越 10 次图块边界变化。为观察跨块数字特意选择了这段路，结果不能外推至全程。

|指标|纯计时字段|原路线包|沿线标注版|
|---|---:|---:|---:|
|完整数字帧 / 已识别画面|无地图|142 / 512|480 / 512|
|有数字但图案不完整的帧|无地图|0|0|
|名义 GPX 时刻到首次看到对应地图的 P95|无地图|668 ms|685 ms|
|模拟器状态栏最高读数|5.3 kB|115.4 kB|117.5 kB|
|FIT 计时内定位点|50|50|53|
|两次定位间最长计时间隔|4 秒|4 秒|5 秒|
|FIT 里程|705.43 米|705.43 米|700.42 米|
|末圈终点对应的输入秒|132|132|131|
|活动摘要终点对应的输入秒|12|12|12|

- [内存状态栏](measurements/beijing/route-labels/status.png)每组采样 528 次，每秒四次。修复后的暂停截图还显示字段自身 110 次读取的最高值 120,248 字节。采样可能遗漏瞬时峰值。
- 从第 4 秒开始，按道路和地形图案匹配位置，排除内存框、红点和数字的影响。两组地图各 512 帧均能唯一匹配，中心红点均在。按[首轮确认的五个数字](measurements/beijing/route-labels/digits.png)在预计锚点检查完整橙色像素。新版 480 帧都有跨块标注，另外 32 帧为暂停状态。逐帧记录见[原路线包](measurements/beijing/route-labels/plain-frames.json)和[沿线版](measurements/beijing/route-labels/map-frames.json)。
- 延迟统计排除首尾及暂停附近，两组各匹配 114 个候选时刻。由屏幕取样的首次命中时间减去输入计划时间，包含回放调度和采样误差，不代表实际 GPS 回调耗时。FR255-BJ-West51-Focus.html 配对了 129 个输入位置，其中原版 36 处、新版 121 处出现完整数字。网页计入暂停段，每处只取首次匹配画面。
- 三份活动通过 CRC 和两套 FIT 解码核对，都保存了两个计时区间和两圈，49 个定位输入三者共有。**三组活动摘要终点都指向首圈终点，且都没有有效心率。** 对照组也加载了字段。仍需用普通版真机与完全不加字段的原厂运动做对照，核对记录间隔、心率、终点、同步和耗电。10 小时综合验收尚未完成。

## 自己生成和复核

桌面工具 `python map_manager.py` 选择个人 Beta 数据字段，勾选“要求 20 米等高距”“优先沿路线标注海拔（单条路线包）”和“使用北京全市路网提取文件”。与全市底图合并时需关闭沿线标注，以免遮挡底图的道路和已有标注。默认生成规则保持原样。

命令行先按[路线打包](beijing-routes.md)配置 SDK、签名和数据。把实际构建的两个目录代入下方 OLD、NEW，使用同一签名。测试命令要求西山固定样本、四块原始 HGT 和旧路网裁剪文件。

```bash
python prepare.py build/focus/inputs/west.gpx --beijing --beta --interval 20 --route-labels
bash tests/west_sim.sh "$NEW" "$OLD" build/focus/inputs/west.gpx build/control.prg --route-labels
```

FR255-BJ-West51-Focus-Review.zip 包含两份程序、原始模拟器截图、活动 FIT、回放文件、制图输入、首轮暂停样本及报告。在新检出的仓库根目录解压后可直接复核，无需启动模拟器。

```bash
python -m tools.route_label_review build/focus/new build/focus/old build/focus/inputs build/focus/recheck
python -m tools.route_label_preview build/focus/new/label-run build/focus/recheck build/focus/compare.html
```

新版 IQ 的 SHA-256 为 `9d90fe62fac08dc110f1bc11a62a499efeb8f3cd3ea7f01ce084824c0fb826fe`。地图数据 © [OpenStreetMap 贡献者](https://www.openstreetmap.org/copyright)，ODbL 1.0。高程来自 [AWS Terrain Tiles Skadi](https://registry.opendata.aws/terrain-tiles/)。
