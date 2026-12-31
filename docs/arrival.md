# 环线末段的距离、终点旗和接近提示

在原厂运动中使用 `field.prg` 整页数据字段。独立看图应用 `app.prg` 共用导航和绘图代码。两者都从已打包的 GPX 读取目标，不读取已保存的 FIT。旧包需用新版本重新生成。

|出发后|接近终点|终点附近|
|---|---|---|
|![环线出发](measurements/arrival/out-map-4.png)|![黑白终点旗](measurements/arrival/end-map-94.png)|![接近终点](measurements/arrival/end-map-112.png)|

- 还有不到一公里时，沿线剩余距离向上取整到 10 米。这样还剩 42 米时会显示 50 米，避免提前显示 0.0 km。距离来自路线投影，精度受 GPX、GPS 和匹配影响。
- 路线进度至少达到 75% 且剩余不超过 250 米时，整页跟随模式可以显示黑白旗。**旗杆下端指向 GPX 末点**。末点必须位于不遮挡顶部文字和下方海拔图的区域，放大地图时可能暂时看不到。旗杆接近红点时优先显示定位点。暂停、失锁、偏航、平移和路线匹配不确定时隐藏旗子。
- 在上述末段内，沿线剩余和到末点的直线距离都不超过 20 米才显示 `NEAR END`。若沿线剩余已不超过 20 米，但直线距离还较远，显示 `END ?`。GPS 恢复和返回路线提示优先。20 米是原型阈值，尚未在山地真机上标定。
- 接近提示随定位变化，不锁定完赛状态，不能判断是否经过所有检查点。丢失定位后直接在终点附近启动，或在重合路段无法确定圈次时可能不显示。照常使用原厂运动停止、保存并核对 FIT。

## 同一环线的三组对照

[香港公开路线](v04.md)首末点相距约 2.3 米。采用同一个临时签名的 fr255 地图字段，分别播放起点之后的路线和终点之前的路线。第三台断网模拟器使用[纯计时字段](../profile/control/Control.mc)播放相同终点输入。三组均使用 Connect IQ SDK 9.3.0。

从真实 GPX 沿线每 5 米插值，每秒输入一个位置，时间、速度和固定的 200 米输入海拔为合成。终点组从最后 530 米开始，在播放第 106 秒到达末点，然后重复输入该点。计划提前 0.4 秒启动计时，在播放第 13 秒手动分圈，26 至 35 秒暂停，120 秒停止，再过 0.4 秒保存。GPX 在暂停期间继续播放。

### 实际回放与记录

[完整复测数据](measurements/arrival/report.json)中，三台模拟器的起播相差 3 毫秒。两个地图组各采集 120 张整页画面。均从第二张起连续检出中央红点。出发组没有出现终点旗或接近提示。终点组在播放后 71.125 秒首次检出旗子，此后 49 帧均可见，旗杆底端与计划位置最大相差 2.36 像素。按计划应在 102 秒进入最后 20 米，106 秒到达终点。第一次读到 `NEAR END` 在 104.132 秒，此后直到最后一张均可读到，共 16 帧。这些时刻按主机采样计算，不能推算每次定位的显示延迟。

|组别|计时内定位数|最长计时间隔|净计时比操作表多|摘要终点距末圈|模拟器最高读数|
|---|---:|---:|---:|---:|---:|
|出发地图|40|4 秒|0.978 秒|431.0 米|119.2 kB|
|终点地图|38|12 秒|0.998 秒|413.9 米|119.0 kB|
|终点纯计时|41|11 秒|0.891 秒|413.9 米|5.3 kB|

**原厂记录共存仍待验证。** 三份 FIT 均通过 CRC 和双解码核对，手动分圈、暂停、恢复和停止均在 2 秒容差内配对。两组终点回放的最后定位和末圈终点距 GPX 末点仅 0.01 米。仍有以下问题。

- 三份活动摘要的终点均与第一圈终点重合。保留摘要与末圈不符的三项告警。
- 两组终点回放均在到达后重复输入相同坐标。按各自 FIT 时间轴，地图组第 109 至 121 秒、纯计时组第 109 至 120 秒均无中间记录，期间没有暂停。保留两项间隔告警。两组都运行 Connect IQ，不能仅凭此试验把间隔归因于地图，也不能排除地图在真机上的影响。
- 三份文件均无心率和步频数据。自动分圈、真实传感器、无字段原厂基线、十小时续航和 Garmin Connect 同步均需实测。独立应用本轮完成编译，三组对照只运行数据字段。

每组有 480 次[状态栏采样](measurements/arrival/samples.json)。人工逐行读取[本次图样](measurements/arrival/status.png)和[参考图样](measurements/arrival/status-reference.png)，按像素完全相同的图样归类，1,440 次均可识别。分母沿用模拟器标注的 252.4 kB。最高采样读数不能用于判定真机 205 KiB 峰值上限。

首次试验有采样偏离计划达 3.285 秒，超出 1 秒容差，未计入结果。只保留人工核对的状态栏图样和[接近提示字形](measurements/arrival/near-reference.png)用于比对。新版第一次启动未等到模拟器窗口，播放前退出。改为等待窗口就绪后重试，采样最大偏离 259 毫秒，未放宽容差。

## 长路线绘图与进度

[扩展字段测试日志](measurements/arrival/simulator.log)来自 `make hk-nav` 相同的地图与测试命令，使用固定 OSM 框。与普通自动打包的 OSM 裁剪范围有差异。两套输入都有 612 块地图和 148 处高程标注。

- 使用 1,717 个 GPX 原始点连续绘制三遍，共 5,151 帧，累计加载 2,374 块，最多同时保留 30 块。测试中更新和绘图耗时 P95 为 11 毫秒，换块时最长 629 毫秒。这段计时没有测量 GPS 产生至实际屏幕显示的全链路延迟。
- 单独将路线插值为 36,001 个位置，按一秒一步传入模拟时间并加入两轴各约 6 米的正弦扰动。未出现偏航告警或超过 150 米的进度跳变。最大进度偏差 37.73 米。第 35,985 秒首次提示接近终点，直到最后一秒，合计 16 个位置。该项没有每秒绘制画面，不能替代十小时真机长测。
- 首版扩展测试在加载瓦片时发生栈溢出。修订版将绘图循环的局部变量放到资源刷新之后的独立函数，三次绘图通过。提示计数测试也改用字符串内容比较。扩展测试版内存预算为 8,384,568 字节，包含测试轨迹和计时数组，不能据此判定普通字段内存。20 项断网模拟器字段测试均通过。

## 对照完整 GPX 和活动记录

[后续折返对照](turn.md)可用 `--bends` 在弯道和折返位置补充抽查。以下仍记录等距抽查的原始结果。

环线的首尾位置接近，仅看起终点可能把漏记中段的活动当成完整轨迹。将规划时的单段 GPX 和原厂 FIT 放在本地，在项目 Python 环境运行下列命令。该工具只需 `fit-tool==0.10.0` 解码 FIT。使用整条规划路线，不要用只有起终点的现场标记表代替。

```sh
python -m tools.course_check build/route.gpx build/outdoor/field01.fit > build/outdoor/order.json
```

- 核对 FIT CRC，读取计时窗口内的逐条定位。按球面距离累计 GPX 里程，等分成间隔不超过 250 米的抽查点。首尾使用第一和最后一条计时内定位，中间按时间顺序找半径 30 米内的最早样本。相同时间戳不能用两次，不跨过漏点继续计数。支持 120 米至 1,000 公里的单段轨迹。
- `endpoint_zones_overlap` 表示首尾的 30 米区域有重合。`matched_prefix` 是从起点起连续核实的抽查点数。`first_missing_m` 给出第一个未能按序核实的沿线位置。退出码 1 提示人工复核。结果不含绝对时间、经纬度或设备标识。
- 缺样、暂停、偏航、轨迹误差、从路线中途开始或反向运动都可能使抽查中断。紧密折返、重复圈和抽查点之间的捷径可能漏判。即使所有点都能配对，仍需核对独立检查点和[原厂无字段对照](outdoor.md)。这些抽查参数不改变正式验收标准。

### 香港环线抽查结果

|输入|首末点各距规划端点|连续配对数|第一个未核实位置|
|---|---:|---:|---:|
|合成完整 FIT|0.00 米|208 / 208|无|
|逆向定位序列|2.34 米|3 / 208|748.55 米|
|中途缺 3,000 点|0.00 米|87 / 208|21,707.97 米|

[三组结果](measurements/arrival/course.json)均保留首末位置，单靠端点检查无法排除两个反例。首尾道路部分重合，逆向序列仍能匹配头三个抽查点。首个未配对位置只表示无法再按顺序核实，不能当作异常的精确起点。抽查取的是首次进入半径的样本，最大偏移不能用来评价 GPS 误差。

另用本次模拟器保存的终点地图组 FIT 复核。对照末段 530 米回放 GPX 时，4 个抽查点均通过。对照香港完整路线时，首条定位不在起点 30 米内，连续配对数为 0 / 208。两份报告使用同一份 FIT。

完整组按原始香港 GPX 每秒插值，生成一份含 36,001 条定位的合成 FIT，再经 CRC 和计时窗口解析。两个反例直接使用同一组经纬度，将顺序反转或去掉第 15,000 至 17,999 秒的样本。这些数据只验证检查工具。球面距离累计为 51.65 公里，手表制图局部投影为 51.71 公里，二者均来自同一条路线。以下命令在新目录生成合成活动，不要将其当作实际运动上传。

```sh
python -m tools.course_trial build/order-demo > build/order-demo.json
python -m tools.course_check build/hk/route.gpx build/order-demo/synthetic.fit
```

## 如何复算

在仓库根目录按 README 安装制图依赖，并安装 `fit-tool==0.10.0` 和 `garmin-fit-sdk==21.225.0`。用 `make hk` 获取固定 GPX 或复用已有的 `build/hk/route.gpx`。下载测试证据包并解压至空目录 `build/arrival`，使用以下命令复算。活动摘要终点和定位间隔均有告警，程序写完报告后返回 1。

```sh
(cd build/arrival && sha256sum -c SHA256SUMS)
status=0
python -m tools.arrival_trial build/arrival --screens build/arrival/recheck \
  --html build/arrival/check.html > build/arrival/check.json || status=$?
test "$status" -eq 1
cmp build/arrival/check.json docs/measurements/arrival/report.json
cmp build/arrival/check.html build/arrival/report.html
diff -qr build/arrival/screens build/arrival/recheck
```

重新采集需要 Docker 和[固定 SDK 模拟器镜像](../tests/simulator.sh)。构建后将下面的 `PACKAGE` 设为本次生成的目录，输出目录 `build/arrival-new` 需不存在。首次下载自动打包缓存需要联网，缓存齐全可以给 `prepare.py` 加 `--offline`。

```sh
make hk-nav
python prepare.py build/hk/route.gpx --build --target both --output build/test-release
bash tools/control-build.sh
bash tests/dwell_sim.sh build/arrival-new "$PACKAGE/field.prg" build/control.prg --arrival
```

[打包清单](measurements/arrival/package.json)保留程序、GPX 和制图输入校验值。重采时先用 `python bundle.py "$PACKAGE/FR255-Pro.zip" --gpx build/hk/route.gpx --copy "$PACKAGE/field.prg"` 核实程序。重新签名、地图数据和主机调度可能改变结果。

[画面和记录复核脚本](../tools/arrival_trial.py)按主机时间读取原始 260×260 画面。每秒取一帧。按黑白格纹识别旗面，反推旗杆下端。对照原始 GPX 的计划位置，允许 6 像素误差，包含取整、模拟器输入和绘制延迟。地图为北向上，每像素 4 米。此误差检查不测量定位显示延迟 P95。状态栏每秒采样四次，模拟器采样最高值无法证明实时峰值或真机耗电达标。

道路和山径 © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)，ODbL。高程来自 [AWS Terrain Tiles Skadi](https://registry.opendata.aws/terrain-tiles/)。请勿把模拟器 FIT 作为实际活动上传。
