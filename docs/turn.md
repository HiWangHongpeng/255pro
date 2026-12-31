# 到达终点后，FIT 能否区分停留和往返？

[上次环线回放](arrival.md)在终点后持续输入同一坐标。地图与纯计时两组都出现超过 5 秒的定位间隔。这次保持停止计时的时刻不变，对比抵达后留在原地和沿来路折返再回到终点。两组的起点、终点和路线前段完全相同。

|首次接近终点|沿来路折返|再次接近终点|
|---|---|---|
|![首次接近](measurements/turn/turn-map-108.png)|![折返点](measurements/turn/turn-map-131.png)|![再次接近](measurements/turn/turn-map-150.png)|

## 如何复核自己的活动

在本地准备规划时的单段 GPX 和原厂 FIT，安装 `fit-tool==0.10.0` 后从项目根目录运行。仅输出沿线米数、相对时间及偏差，保留两份输入文件原样。

```sh
python -m tools.course_check route.gpx field01.fit --bends > order.json
```

1. 规划 GPX 仍按球面累计距离等分，间隔不超过 250 米，保留首尾。若不加 `--bends`，只使用这组抽查点。
2. 在相邻两点间按走过的路程比例在直线上插值，与原 GPX 对应顶点比较。若最大差距超过 30 米，将差距最大的原顶点加入抽查点，再检查拆开的两段。即使一段沿原路折返，先后经过同一坐标也可以对应不同里程。
3. 按经过顺序逐个匹配半径 30 米内的计时定位。只认严格递增的时间戳，首尾分别取首末条计时定位，不用活动摘要补点。`added_stations_m` 列出额外抽查的沿线米数，`spacing_m` 表示等分时的原始间距。
4. `matched_prefix` 是从起点连续核实的抽查点数。首个未匹配位置见 `first_missing_m`。退出码 1 表示需要复核。偏航、暂停、失锁、路线版本不同或采样稀疏都可能中断检查。半径重叠、短捷径或重复圈也可能让漏记未被发现。抽查全部配对仍需核对时间、里程和实地标记。

[批量核查](outdoor.md)时，把规划路线命名为 `field01.course.gpx`，与 `field01.fit` 和独立测定首末位置的 `field01.gpx` 放在一起。检测到规划路线后自动增加弯道抽查，结果写入 `fit.course`。短测对照网页可以展开“规划路线与 FIT 经过顺序”。长测查看 JSON。没有提供规划路线时保持原有检查。

## 四组断网回放

使用 Connect IQ SDK 9.3.0 的四个 fr255 模拟器。两台装同一份[普通地图字段](measurements/arrival/package.json)，两台装相同的[纯计时字段](../profile/control/Control.mc)。原厂模拟面板控制活动。程序、输入和 FIT 的 SHA-256 见[复测记录](measurements/turn/report.json)。

以香港公开 GPX 的最后 530 米为基础，每秒前进 5 米。时间、速度和固定的 200 米输入海拔为合成。起播前约 0.4 秒开始计时，第 13 秒手动分圈，第 26 至 35 秒暂停，其间 GPX 继续播放。第 106 秒抵达末点，两种输入到第 111 秒完全相同。

- 停留组 `stay` 继续输入末点。
- 折返组 `turn` 从第 111 秒起沿来路前进 100 米，第 131 秒掉头，计划第 151 秒回到终点。
- 四组均在第 151 秒停止计时，约 0.4 秒后保存。两份 GPX 在停止后仍有相同的末点输入。记录状态栏每秒四次，表盘每秒一次。FIT 和主机计时的零点不同，不把最后一秒的计划位置当作实际写入位置。

## 四份 FIT 与画面

**四份记录都能通过原先的 4 点抽查。增加 3 个弯道和折返点后，两份折返记录完整匹配，两份停留记录均未能证明经过折返点。** 这里将同一份含往返的规划 GPX 用于四次核查，刻意让停留组充当缺段的反例。停留组的实际输入不含往返，不能把它未走的路程计为记录丢失。

|组别|计时内定位数|FIT 里程|最长间隔|折返路线顺序核查|末定位距终点|模拟器最高读数|
|---|---:|---:|---:|---:|---:|---:|
|停留地图|38|512.21 米|43 秒|5 / 7|0.01 米|119.0 kB|
|折返地图|53|715.75 米|5 秒|7 / 7|4.99 米|119.0 kB|
|停留纯计时|39|512.21 米|43 秒|5 / 7|0.01 米|5.3 kB|
|折返纯计时|51|715.52 米|4 秒|7 / 7|4.99 米|5.3 kB|

- 折返 GPX 的球面累计长度为 728.84 米。额外检查的位置为 159.62、529.06 和 628.95 米。两份停留记录都从 628.95 米处无法继续核实。两份折返记录在 FIT 第 133 秒都有距终点 94.89 米的定位，随后逐渐回到终点附近，末定位仍未到达精确末点。FIT 里程与 GPX 弧长的差异需结合运动暂停和[里程对照](distance-trial.md)理解。
- 从最后定位到停止，停留地图组为第 109 至 152 秒，停留纯计时组为第 108 至 151 秒，均没有中间记录或暂停。这两段 43 秒空档只出现在持续重复末点输入的条件下。折返时两组均无超过 5 秒的间隔。这里每个组合只有一次试验，纯计时字段也运行 Connect IQ，无法确定真机记录策略或推断地图对实物的影响。
- 4 份 FIT 的 CRC、双解码和圈次核对均通过，手动分圈、暂停、恢复、停止各有对应事件，摘要净计时比按键表多 0.952 至 0.982 秒。**4 份活动摘要终点都与第一圈终点重合**，距末圈终点 408.91 至 413.90 米。总报告保留 4 项摘要告警和 2 项间隔告警。4 份文件均无心率或步频。自动分圈、真实传感器、原厂无字段活动和同步仍待真机核查。
- 起播相差最多 9 毫秒。两张地图均从第二帧开始连续检出红点。折返组在起播后 105.122 秒首次检出 `NEAR END`，117.122 秒不再显示，150.130 秒再次出现。[停留组](measurements/turn/stay-map-131.png)从第 105 帧起一直显示到最后一帧，按 0 开始编号。两张地图的旗杆位置相对计划位置最大偏差分别为 3.44 像素和 3.27 像素。采样时刻不能代替定位到显示的全链路延迟。
- 每组 604 次[状态栏采样](measurements/turn/samples.json)，采样偏离计划最多 357 毫秒。[全部 14 种图样](measurements/turn/status.png)都与人工读过的图样逐像素相同。表中沿用模拟器的 kB 标注，不能证明 205 KiB 真机峰值达标。

## 香港完整路线回归

仍用[上轮的合成 FIT](arrival.md#香港环线抽查结果)验证同一条 51.65 公里球面长度的路线。36,001 个计时定位按顺序匹配原有 208 个抽查点，新增 125 个弯道抽查点后为 [333 / 333](measurements/turn/full.json)。该文件用于检查算法，不能代替计时十小时的实地活动。

## 复算与重新采集

按 README 安装制图依赖和两套解码器 `fit-tool==0.10.0`、`garmin-fit-sdk==21.225.0`，用 `make hk` 准备固定香港路线，或复用同一份 `build/hk/route.gpx`。将证据包解压至空目录 `build/turn`。总报告保留原始告警，正常复算这份证据时返回 1。

```sh
(cd build/turn && sha256sum -c SHA256SUMS)
status=0
python -m tools.turn_trial build/turn --screens build/turn/again \
  --html build/turn/review.html > build/turn/review.json || status=$?
test "$status" -eq 1
cmp build/turn/review.json docs/measurements/turn/report.json
cmp build/turn/review.html build/turn/report.html
diff -qr build/turn/again build/turn/screens
```

要重建全程合成 FIT 并核查新增的抽查点，使用一个全新目录。

```sh
python -m tools.course_trial build/turn-long > build/turn-long.json
python -m tools.course_check build/hk/route.gpx build/turn-long/synthetic.fit --bends > build/full.json
cmp build/full.json docs/measurements/turn/full.json
```

重新采集需要 Docker、[固定镜像](../tests/simulator.sh)及[上轮安装包](arrival.md#如何复算)中的 `field.prg`。将 `PACKAGE` 设为已解压的目录，输出目录须不存在。采集时宿主调度和模拟器时间可能改变结果。若有新内存图样，请先人工逐行核对再更新对照表。

```sh
bash tools/control-build.sh
bash tests/dwell_sim.sh build/turn-new "$PACKAGE/field.prg" build/control.prg --turn
```

香港公开路线来自 TrailArc 的 HK100 The Half。道路及山径 © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)，ODbL。高程来自 [AWS Terrain Tiles Skadi](https://registry.opendata.aws/terrain-tiles/)。模拟器活动请勿上传到 Garmin Connect。
