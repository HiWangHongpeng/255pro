# 18 秒没有新位置，地图当时在做什么？

[上轮香港路线回放](return-guard.md)中，旧版和新版的 FIT 分别出现 18 秒和 19 秒的最长定位间隔。重新核对回放输入，两段都从静止处起算，止于一次 92.29 米的模拟跳变。即使把所有可能的起始点都考虑进去，两段都只含一次坐标变化。旧版对应 13 至 19 秒的相同坐标，新版为 14 至 19 秒。

本轮用同一个新版普通地图字段复测，并加入纯计时字段对照。**两种字段都在停留后跳变时出现了同一段 18 秒间隔。改成匀速移动后，两种字段在这个窗口内都没有超过 5 秒的间隔。** 输入方式会影响对原厂记录的判断。单轮模拟器数据不能证明地图字段对记录完全无影响。

|起播后|停留后跳变|匀速移动|
|---|---|---|
|58 秒|![跳变前](measurements/transition/jump-map-58.png)|![匀速开始](measurements/transition/ramp-map-58.png)|
|71 秒|![仍在偏航位置](measurements/transition/jump-map-71.png)|![已靠近路线](measurements/transition/ramp-map-71.png)|
|77 秒|![跳到终点支路](measurements/transition/jump-map-77.png)|![匀速到终点支路](measurements/transition/ramp-map-77.png)|

[四组详细记录](measurements/transition/report.json)中，跳变组第 57 至 76 帧的地图相对位置只有一个，匀速组有 20 个。两组在第 77 帧都到达参照位置以西约 3 像素、以北约 8 像素处。匀速组较快离开偏航区域，不能用它检验持续偏航提醒。第 71 秒的[跳变计时字段](measurements/transition/jump-control-71.png)和[匀速计时字段](measurements/transition/ramp-control-71.png)均显示 62 秒，期间有一次约 9 秒的暂停。

## 同秒比较会怎样误判

|输入和字段|FIT 第 56 至 77 秒的位置时刻|该段内最长记录间隔¹|全程定位数|全程超过 5 秒的间隔数|全程最长间隔|
|---|---|---:|---:|---:|---:|
|跳变地图|59、77|18 秒|24|7|18 秒|
|跳变计时|59、77|18 秒|24|7|18 秒|
|匀速地图|58、63、68、73|5 秒|27|6|13 秒|
|匀速计时|57、62、67、72、77|5 秒|29|6|13 秒|

¹ 此列取两端都在窗口内的相邻位置。本轮匀速组跨过任一窗口边界的间隔也没有超过 5 秒。全程统计包含活动开始及结束边界。

匀速地图组在固定时段内只有 4 条定位，计时组有 5 条。按回放 GPX 第 56 到 77 秒的**点号**查找，两份记录都唯一命中了第 57、62、67、72、77 点。地图组的 FIT 时间戳依次晚 1 秒，最后一条落在第 78 秒。计时组在第 78 秒还记录过一个位置，可能对应输入第 75 或 78 点，不能唯一归属。这些结果只解释窗口内的计数差，未证明两份活动逐点一致。

## 原厂记录还需复核

四组起播最大相差 4 毫秒。每组各保存一份 FIT，CRC 和两套解码器的计时核对通过。手动分圈、暂停、恢复和停止均能配对，每份文件有两圈和一次暂停。

- 四份 FIT 均没有有效心率和步频。活动摘要终点均与首圈终点重合，距末圈终点 39.82 至 41.80 米。摘要净计时比按键记录多 0.997 至 1.028 秒。
- 跳变两组与匀速地图组各有一条位置与同秒输入相差 31.29 米，末条位置距输入终点 31.84 米。匀速计时组末条距终点 13.96 米。回放输入比按键停止时刻多约 8 秒，保留这些告警。匀速组两份活动总里程分别为 295.33 和 297.48 米。
- [状态栏](measurements/transition/status.png)每组采 476 次，四组共 1,904 次。地图字段最高显示 119.1 kB，纯计时字段为 5.3 kB。最大采样时刻偏差 156 毫秒，不能排除瞬时内存峰值。
- 这项实验未改手表程序。真机仍需同一块普通版手表、相同设置、无字段与普通字段交替对照，分别覆盖真实停留和匀速移动。保留[原厂记录验收门槛](acceptance.md)，定位良好时任何新增长间隔都要查明。

## 两组输入怎样对齐

使用 TrailArc 的 HK100 The Half 公开轨迹，底图沿用[上次普通字段](measurements/return-guard/package.json)。真实路线全长 51.71 公里，等高线来自 [AWS Terrain Tiles Skadi](https://registry.opendata.aws/terrain-tiles/)，道路和山径 © [OpenStreetMap 贡献者](https://www.openstreetmap.org/copyright)，ODbL。时间、偏移和高度为合成输入，不能用于实地导航。

- 两份 GPX 都是每秒一点，前 57 点逐字节相同。第 56 秒在去程第 375 米以南 60 米。第 76 秒落在终点附近的第 51,320 米。两点相距约 92.29 米。第 76 秒起两份输入完全相同，包括第 99 秒返回去程时的第二次跳变。
- 原始输入 `jump.gpx` 与[上轮返回验证](return-guard.md)的 GPX 散列一致。第 57 至 75 秒都停在同一位置。匀速输入 `ramp.gpx` 把这 19 点换成经纬度线性插值，每秒约 4.61 米。这一改动同时改变停留时间和最大单秒位移，无法单独估算两者各自的影响。
- 四个断网 SDK 9.3.0 模拟器分别加载地图字段和[纯计时字段](../profile/control)。全部在开始播放前约 0.4 秒开始计时，起播后第 13 秒手动分圈、第 26 秒暂停、第 35 秒恢复、第 119 秒停止，约 0.4 秒后保存。分析器核对每份输入、程序散列及操作表。计时端显示 CONTROL，依然运行 Connect IQ。
- FIT 位置取首次计时起第 56 到 77 秒，包含两端。长间隔取与窗口内部相交、扣除暂停后超过 5 秒的整段，保留原始起止时间。整秒时间戳和播放时刻存在偏差，因此不把同秒当作同一份定位的证据。全程检查单独报告，不能由短窗口代替。

## 屏幕跟随怎样核对

[分析器](../tools/transition_trial.py)以起播第 20 秒的地图为参照，此时模拟位置已停留约 8 秒。提取青色规划线、绿色山径和褐色等高线，去掉边缘。在横纵各 ±24 像素范围搜索重合像素最多的平移量，要求结果唯一且至少覆盖参照线条的 70%。屏幕中心的位置变化与底图移动反向。仅用于固定底图的 1× 视图。

对第 52 到 80 秒的每帧，分别计算它与本秒、前一秒、前两秒 GPX 相对位移的平面距离。每像素约 4 米。最小距离大于 2 像素时提示复核。多个时刻可以对应同一位置，手表绘制也有像素取整，不能据此推断回调时间、P95 延迟或真机 GPS 精度。

## 复算

按 README 安装 Python 依赖和两套 FIT 解码器 `fit-tool==0.10.0`、`garmin-fit-sdk==21.225.0`，通过 `make hk` 准备固定 GPX。证据包解压到空目录 `build/transition-review`。请勿把模拟器 FIT 上传到 Garmin Connect。分析器保留活动异常，在报告写完后返回 1。

```sh
set -e
d=build/transition-review
(cd "$d" && sha256sum -c SHA256SUMS)
status=0
python -m tools.transition_trial "$d" --screens "$d/review" --html "$d/review.html" > "$d/review.json" || status=$?
test "$status" -eq 1
cmp "$d/review.json" docs/measurements/transition/report.json
cmp "$d/review.html" "$d/report.html"
diff -qr "$d/screens" "$d/review"
python -m tools.replay_gaps "$d/jump.gpx" "$d/jump-map.fit" "$d/jump-control.fit" --steps
```

`--steps` 也适用于其他逐秒回放。按 FIT 时刻前后 3 秒、位置相距不超过 1 米查找输入候选。遍历所有时间非递减的端点组合，报告最大单秒位移和坐标变化、重复的秒数范围。各指标的上下界可能来自不同组合。跨暂停、同一端点有多条记录或缺少候选时保留空值。不能用普通规划 GPX 代替逐秒输入。

要复算上轮 18 秒和 19 秒的间隔，将上轮证据包解压至 `build/guard-review` 后执行以下命令。检查两个 `runs` 中计时最长的 `gaps` 条目。

```sh
d=build/guard-review
python -m tools.replay_gaps "$d/return.gpx" "$d/return-new.fit" "$d/return-old.fit" --steps
```

重新采集需准备 Docker 和本地 Connect IQ SDK。将香港 ReturnGuard 包里的 `field.prg` 放到 `build/map.prg`，保留已签名原件。用下列命令另建对照字段和新输出目录。

```sh
bash tools/control-build.sh
bash tests/dwell_sim.sh build/transition-new build/map.prg build/control.prg --transition
```
