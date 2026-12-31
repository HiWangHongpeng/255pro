# 原厂 FIT 间隔和定位回调

[上次的偏航回放](pulse.md)中，三组在第 35 至 57 秒都没有中间位置记录。诊断日志里却持续收到位置。本次用 Garmin 官方 [FitContributor](https://developer.garmin.com/connect-iq/api-docs/Toybox/FitContributor.html) 接口，在独立的模拟器诊断字段中记录累计回调数。这样可以直接用同一份 FIT 的两条记录计算差值，不用把主机、字段和 FIT 的三个时钟强行对齐。

**普通安装包保持原样。** [诊断程序](../profile/Counter.mc)使用单独的应用 ID。只有指定 `--counter` 或 `--constant` 构建时，才在临时清单中增加 FitContributor 权限。该程序只供断网模拟器测试，未加入面向手表的安装包。它不创建活动、不控制计时、不改写原生坐标、心率或里程。原厂活动决定何时记录与保存。

## 测量方法

- 使用 SDK 9.3.0 的三个 fr255 模拟器，分别运行普通地图字段、附加计数的诊断地图字段和纯计时字段。与上次使用相同的香港 51.71 公里地图和 163 秒人工偏航回放。第 13 秒手动分圈，第 26 秒暂停，第 35 秒恢复。GPX 在暂停中仍继续播放。三个模拟器均断网，未扩大字段预算。
- 诊断字段只在原厂计时处于运行状态、地图接受本次定位且不在等待或暂停状态时加一。相同坐标可以对应多次有效回调。使用两个无符号 32 位开发者字段，记录消息的 `fr255_fixes` 和活动摘要的 `fr255_total`，各 4 字节。计数在活动重置时清零，不随分圈或短暂停表归零。拒绝将多次重启的日志拼成一次测试。
- 计数调用和诊断日志都会增加负担。核对诊断字段计数只能说明该实例收到多少次有效定位回调。它无法确认每次定位均来自新卫星观测，也不能推断另外两组在同一秒收到的回调数。两条记录之间的累计值之差还受写入顺序和整秒时间戳影响。
- 使用 fit-tool 和 Garmin FIT SDK 独立解码原厂记录与附加计数，另核对计时事件、分圈、位置、心率、步频和文件 CRC。对有且仅有一条位置记录的两个端点计算计数差。跨暂停、端点缺失、同秒多个位置或某端未写入计数时保留空值。所有超过 5 秒的计时间隔仍按原规则保留。

## 第一轮结果

![三种字段保存的位置记录](measurements/counter/timeline.svg)

横轴为从首次启动算起的 FIT 经过秒数，竖线为位置记录，灰色为暂停。三组起播相差 1 毫秒。普通地图程序和纯计时程序与上次相同，变更的只有诊断程序。程序与回放输入的 SHA-256 见[第一轮统计](measurements/counter/report.json)。

|字段|计时内位置记录|超过 5 秒的间隔|最长间隔|FIT 字节数|状态栏采样最高值|
|---|---:|---:|---:|---:|---:|
|普通地图|27|16|22 秒|3,986|119.3 kB|
|动态计数|157|0|1 秒|7,765|122.3 kB|
|纯计时|28|15|21 秒|4,008|5.3 kB|

普通地图组第 35 至 57 秒之间没有中间位置记录。同期动态计数组在两个端点的计数分别为 27、49，期间另有 21 条位置记录。该组计时运行时累计 155 次有效定位回调，[日志](measurements/counter/probe.csv)与 FIT 摘要一致。FIT 在启动、暂停、恢复、停止边界都留有位置，包含第 0 秒的零值以及暂停和恢复两端相同的 27，位置条数与回调次数因此不同。不能将这一组新增的记录回填到普通地图组。

动态计数组的回调至绘制结束 P95 为 34 毫秒，最长 157 毫秒。整个回放期间内部内存采样最高 126,488 字节。普通地图组不输出这些日志，最高读数来自[状态栏](measurements/counter/status.png)的 [652 次采样](measurements/counter/samples.json)，可能漏掉瞬时峰值。三组 FIT 的里程均为 303.82 米，净计时比操作表长 0.960 至 1.001 秒。三组中活动摘要与末圈终点分别相距 32.96、35.96、35.96 米。

## 第二轮方法

保留相同的逐秒 GPX 与原厂按键计划，三个模拟器全部运行带日志的地图字段。

- 无计数组只输出原先的诊断日志，未创建 FIT 开发者字段。
- 动态计数组复用第一轮带计数器的同一份程序。
- 固定值组与动态计数组使用相同应用 ID 和相同开发者字段声明。构建脚本仅在临时副本中改动记录字段的赋值，令每次调用都写入 0。活动摘要仍然累计有效回调。两种变体分别签名，并在独立模拟器中运行。

## 第二轮结果

![三种诊断字段保存的位置记录](measurements/counter/fixed/timeline.svg)

|字段|运行中有效定位回调|计时内位置记录|最长间隔|FIT 字节数|回调至绘制结束 P95|
|---|---:|---:|---:|---:|---:|
|无计数|155|26|21 秒|3,986|19 毫秒|
|动态计数|155|157|1 秒|7,765|31 毫秒|
|固定值|155|156|1 秒|7,765|29 毫秒|

[无计数](measurements/counter/fixed/pulse-map.csv)、[动态计数](measurements/counter/fixed/probe.csv)、[固定值](measurements/counter/fixed/pulse-control.csv)三份日志的有效回调最长间隔分别为 1.127、1.154、1.184 秒，含暂停和等待时的预览。无计数组在 FIT 第 36 至 57 秒没有中间位置。动态计数和固定值两组各保存 157 条 record，摘要计数同为 155。固定值组 157 条的附加值全部为 0，首条没有坐标，所以有 156 条计时内位置记录。详见[第二轮统计](measurements/counter/fixed/report.json)。

**本次模拟器中，附加在每条记录上的数值即使始终为零，也观察到了逐秒记录。** 三组收到同样多的有效回调，却留下不同密度的记录。单凭 FIT 间隔无法推算字段漏收了多少次定位。试验还没有把注册字段、反复调用 `setData` 和更新活动摘要这三个因素分开，也不能推出真机会改变记录策略。两次动态计数的文件都明显大于普通字段，暂不将诊断功能合入普通安装包。

两轮六份 FIT 通过 CRC、双解码、手动分圈、暂停、恢复与停止核查，计时与按键差异在 2 秒内。摘要终点仍全部与首圈终点重合，距末圈 32.96 至 35.96 米，全部缺少心率和步频。数据密度提高没有解决摘要终点偏差。[原厂记录验收](acceptance.md)仍需要同一块真机、相同设置下无字段和普通字段的对照，另测自动分圈、耗电、十小时稳定性和同步。

运行 `python -m tools.fit_source activity.fit` 或[户外批量复核](outdoor.md)时，若发现上述任一同名开发者字段，会标记为需单独核查。模拟器写出的开发者应用 ID 为全零，因此只用字段名提示可能混入实验版本，仍须人工核对设备和安装记录。

## 如何判断输入在移动还是停留

在模拟器的逐秒 GPX 中，同一个位置可能对应许多输入秒数。`tools.replay_gaps` 新增 `--motion`，在 FIT 位置时刻前后 3 秒内找距离不超过 1 米的候选点，保留所有时间顺序不倒退的端点组合。对每种组合沿 GPX 累加球面距离，并统计相邻经纬度完全相同的秒数。报告路径长度和重复秒数各自的最小、最大值。重复秒数属于输入时间轴，允许与 FIT 时长不同。候选范围只受局部端点约束，不推断唯一的全程对应关系。

上次第 35 至 57 秒的间隔中，起点与输入第 32 至 38 秒的任一点匹配，末点与输入第 56 秒匹配。7 种配对的路径长度均约 3 米，重复坐标为 17 至 23 秒。即使端点间距很小，往返路线也可能经过较长路径，工具因此保留路径累计值。真实户外轨迹的定位噪声、设备时钟和采样频率不同，不可直接套用此匹配方法。

## 用证据包离线复算

按 README 安装制图依赖、`fit-tool==0.10.0` 和 `garmin-fit-sdk==21.225.0`，用 `make hk` 准备固定的 `build/hk/route.gpx`。解压配套证据包到空目录 `build/counter`，第一轮位于 `run`，第二轮位于 `check`，在项目根目录执行。分析器若报告待核项会返回 1，查看 JSON 末尾的 `issues`。模拟器 FIT 请勿上传 Garmin Connect。

```bash
d=build/counter/run
(cd "$d" && sha256sum -c SHA256SUMS)
python -m tools.counter_trial "$d" --screens "$d/again" \
  --html "$d/review.html" > "$d/review.json"
cmp docs/measurements/counter/report.json "$d/review.json"
cmp "$d/report.html" "$d/review.html"
diff -qr "$d/screens" "$d/again"
python -m tools.replay_gaps "$d/pulse.gpx" "$d/pulse-map.fit" \
  "$d/pulse-probe.fit" "$d/pulse-control.fit" --motion > "$d/motion.json"
```

第二轮使用下列命令。

```bash
d=build/counter/check
(cd "$d" && sha256sum -c SHA256SUMS)
python -m tools.counter_trial "$d" --isolate --screens "$d/again" \
  --html "$d/review.html" > "$d/review.json"
cmp docs/measurements/counter/fixed/report.json "$d/review.json"
cmp "$d/report.html" "$d/review.html"
diff -qr "$d/screens" "$d/again"
```

第一轮中的 `tools.replay_gaps` 命令也可用于上一轮的偏航证据包，只需将 `d` 改成对应的解压目录。

## 重新采集

按[偏航回放步骤](pulse.md#复算和重跑)准备 SDK、Docker 镜像、普通字段和纯计时字段。下例使用新的空目录生成带计数器的程序。构建器核对原始 GPX、制图缓存与报告。重新签名会改变程序摘要，回放时间也可能变化。

```bash
python - <<'PY'
import json
from pathlib import Path
from tools.diagnostic_build import build_profiles
report, = Path('build/pulse-release').glob('FR*/report.json')
build_profiles(Path('build/counter-profile'),Path('build/hk/route.gpx'),
               json.loads(report.read_text()),with_counter=True)
PY
bash tests/dwell_sim.sh build/counter-new build/pulse-release/FR*/field.prg \
  build/control.prg --counter build/counter-profile/counter.prg
# 若上一条命令返回 1，先确认已生成报告并检查待核项，再继续。
bash tests/dwell_sim.sh build/constant-new build/counter-profile/probe.prg \
  build/counter-profile/constant.prg --counter-check build/counter-profile/counter.prg
```

控制脚本沿用偏航场景的文件名。`pulse-probe.fit` 是带计数器的诊断组，`pulse-map.fit`、`pulse-control.fit` 在第一轮分别为普通地图组和纯计时组，在第二轮分别为无计数组和固定值组。新出现的内存状态栏图案须人工读图后再加入对照表，未辨认时保留未知。
