# 哪种 FIT 写入方式会影响定位记录密度？

**本轮四组各收到 155 次计时中的有效定位回调。仅向逐条记录连续赋值的一组留下逐秒位置记录。** 其他三组最长位置记录间隔均为 21 秒。只更新活动摘要的程序也调用了 155 次 `setData`，最终保存了一条值为 155 的摘要字段。这提供了一个可以进一步测试的办法，用于保存整场统计并减少逐条记录受到的影响。

![四组 FIT 位置记录时间轴](measurements/write/timeline.svg)

横轴为从原厂计时首次启动起算的经过秒数。绿色竖线表示含坐标的计时内记录，灰色表示暂停，浅橙色为超过 5 秒且没有跨暂停的间隔。每组只采集一次，未验证普通版 FR255 实机会采用相同策略。上图和下表均来自[可复算的四组报告](measurements/write/report.json)。

|方式|record 条数|位置数|超过 5 秒|最长间隔|FIT 字节数|绘制完成 P95|
|---|---:|---:|---:|---:|---:|---:|
|仅权限|27|26|16|21 秒|3,986|30 毫秒|
|仅注册|28|28|16|21 秒|4,312|40 毫秒|
|只写摘要|28|28|15|21 秒|4,204|26 毫秒|
|逐条写入|156|156|0|1 秒|7,640|26 毫秒|

- [仅权限](measurements/write/pulse-permission.csv)没有创建开发者字段，首条记录不含坐标。第 36 至 57 秒之间未保存中间位置。整个回放的有效定位回调最长间隔为 1.164 秒。
- [仅注册](measurements/write/pulse-register.csv)的 28 条记录都有开发者字段，全部为缺值。[只写摘要](measurements/write/pulse-session.csv)的 28 条记录都不含开发者字段。两组均在第 35 至 56 秒之间没有中间位置，最长有效定位回调间隔分别为 1.055 和 1.056 秒。
- [逐条写入](measurements/write/pulse-record.csv)的 156 条记录均含有效附加值，累计数从 1 递增至 155，其中 28 出现两次。最长有效回调间隔为 1.231 秒。[上轮固定写入零](counter.md)也观察到逐秒记录。本轮把记录字段的赋值与活动摘要的赋值拆开，但没有测量只赋一次、低频赋值或其他设备与固件。
- 四组起播相差 2 毫秒，2,608 份状态栏采样与计划时刻的最大偏差为 217 毫秒。[状态栏](measurements/write/status.png)最高显示 122.1 至 122.3 kB，[逐次采样](measurements/write/samples.json)均已识别。最高内部采样为 126,456 字节。四组均显示两次偏航、两次返回，未见地图异常退出。[只写摘要组第 56 秒画面](measurements/write/pulse-session-56.png)。
- 四份文件均通过 CRC 和两套解码器核对。手动圈、暂停、恢复和停止与按键顺序一致，净计时比操作表长 0.980 至 1.003 秒，里程均为 303.82 米。**四份活动摘要终点都仍然与第一圈终点重合，距末圈 35.96 米，全部缺少心率与步频。** 逐秒记录没有解决这些问题。

[原厂记录验收](acceptance.md)仍需真机无字段对照、完整轨迹、心率、自动分圈、同步与续航测量。诊断字段可能改变被观察的写入行为，不能用其逐秒结果代替普通包实测。为保护基线，本轮未给用户安装包增加权限或写入任何开发者字段。

## 实验方法

[前两轮对照](counter.md)同时创建了 record 和 session 两种字段。即使向每条记录写入的值始终为零，模拟器也留下了逐秒记录。本轮把两种写入操作拆开。只有[诊断程序](../profile/WriteMode.mc)使用 FitContributor。普通地图安装包、应用权限和固件保持不变。

|组别|启动时|原厂计时中每次有效定位回调|
|---|---|---|
|仅权限 permission|具备 FitContributor 权限，不创建字段|只计数并打印日志|
|仅注册 register|创建一个 record 字段|不调用 setData|
|只写摘要 session|创建一个 session 字段|向活动摘要提交累计回调数|
|逐条写入 record|创建一个 record 字段|向逐条记录提交累计回调数|

四个程序共用相同的应用 ID、权限、地图、日志和代码，只在临时源码副本中替换组别编号，分别编译和签名。均为普通内存预算的诊断地图字段。每个程序在独立断网容器中运行一次，使用 Connect IQ SDK 9.3.0 和 fr255 模拟器，主机脚本控制回放、分圈、暂停、恢复和保存，原厂模拟器决定具体记录时间。程序没有创建新的运动或强制活动保存。接口参考 Garmin [FitContributor](https://developer.garmin.com/connect-iq/api-docs/Toybox/FitContributor.html) 和 [DataField.createField](https://developer.garmin.com/connect-iq/api-docs/Toybox/WatchUi/DataField.html#createField-instance_function)。

回放输入与[偏航试验](pulse.md)逐字节相同。使用香港 HK100 The Half 路线的真实 DEM、道路和山径，离线地图共 612 块。位置取自路线约第 790 米处向侧面模拟的两次往返，最远偏离 72 米，时间、海拔与速度为合成。请勿照偏移轨迹实地行走。第 13 秒手动分圈，第 26 秒暂停，第 35 秒恢复，第 163 秒停止并保存。三种时钟分开使用。

- 按键和采样调度用主机单调时钟。四组起播相差至多 250 毫秒才接受，按键和采样偏差上限分别为 500 和 1,000 毫秒。
- 回调数和赋值次数按字段日志核查。等待、暂停、停止时的定位不计入运行中的回调。仅凭重复坐标不能认定定位已经失效。回调至绘制结束的耗时不含 GNSS 接收和物理屏幕刷新。
- 原厂 FIT 按首次启动计时取经过秒数。记录总数含无坐标的 record，位置数只含计时窗口中的经纬度记录，长间隔统计扣除暂停。诊断计数是该次字段收到的有效位置回调数，不能据此填补缺少的原厂定位。只要 FIT 消息包含开发者字段就计入附加字段统计，零值和未赋值分开核对。

## 真机对照怎样使用这项检查

使用普通安装包做短途对照，保留一组同表、同路线、相同 GNSS 与记录设置的原厂无字段活动。分别核对手表上的每秒记录或智能记录选项、其他 Connect IQ 扩展和配对传感器。用原始 FIT 执行 `python -m tools.fit_source stock.fit field.fit`，文件按活动起始顺序排列。

来源结果中的 `developer` 列出字段声明数、附带开发者字段的 record、lap、session 消息数和每条 record 最多附带几个字段。`record_with_value` 只计入至少一个附加字段有值的 record，零是有效数值。没有发现时该项省略。仅输出数量，不输出开发者字段名称、内容或设备序列号。[户外批量复核](outdoor.md)会提示检查逐条记录中附带的字段，短测对照网页也会并排列出各趟的情况。传感器或其他应用也可能附加字段。发现它们不代表原厂记录一定有问题，未发现也不能证明未加载地图。

## 离线复算

按 README 安装制图依赖，以及 `fit-tool==0.10.0` 和 `garmin-fit-sdk==21.225.0`。通过 `make hk` 准备固定路线 `build/hk/route.gpx`。把本次证据包解压到空目录 `build/write`，在项目根目录执行。分析器发现待复核项时返回 1，并保留 `report.json` 中的 `issues`。模拟器 FIT 请勿上传 Garmin Connect。

```bash
d=build/write
(cd "$d" && sha256sum -c SHA256SUMS)
python -m tools.write_trial "$d" --screens "$d/review" --timeline "$d/review.svg" \
  --html "$d/review.html" > "$d/review.json"
cmp docs/measurements/write/report.json "$d/review.json"
cmp docs/measurements/write/timeline.svg "$d/review.svg"
cmp "$d/report.html" "$d/review.html"
diff -qr "$d/screens" "$d/review"
```

## 重新采集

按[普通包构建流程](pulse.md#复算和重跑)准备 SDK、制图缓存和断网模拟器镜像。下例使用[固定制图报告](measurements/pulse/package.json)。若路线或地图源更新，先用当前地图工具生成对应的普通包，使用其报告并重新核对输入。编译器需要四个独立的程序，模拟器镜像需要足够的可写空间。采用新的空目录，避免其他容器清理影响时钟。

```bash
python - <<'PY'
import json
from pathlib import Path
from tools.diagnostic_build import build_profiles
report = Path('docs/measurements/pulse/package.json')
build_profiles(Path('build/write-profile'),Path('build/hk/route.gpx'),
               json.loads(report.read_text()),write_modes=True)
PY
bash tests/dwell_sim.sh build/write-new --writes build/write-profile
```

各组保留容器内程序和 GPX 摘要、诊断日志、按键事件、原始 FIT、每秒一帧画面和每秒四次的模拟器状态栏截图。重新采集后如有新的内存读数图案，需人工核对 `screens/status.png`，不能按邻近读数估算。最高显示值可能漏掉瞬时峰值。
