# 偏航短振动与原厂计时

普通版 FR255 的原厂运动页面选择 Connect IQ 数据字段 FR255 Pro，建议使用整页单字段。开始、分圈、暂停、恢复、停止、保存都由原厂运动控制。独立看图应用仍只提供视觉提示。此版本只做过模拟器测试，户外请保留可靠的独立导航手段。

## 手表上的提示

|画面|含义与操作|
|---|---|
|[READY](measurements/pulse/ready.png)|尚未开始计时或已退出上一次活动。可预览当前位置，暂不累计路线进度或偏航时间。若同时有 NO GPS，定位仍不可用。|
|[PAUSED](measurements/pulse/pulse-map-30.png)|暂停计时，清除尚未完成的偏航或返回确认计时。恢复后重新累计。|
|[OFF](measurements/pulse/pulse-map-56.png)|连续有效定位超过路线 50 米至少 15 秒后确认偏航。方向指向附近路线，距离为直线距离。请自行判断道路安全性。|
|[ON ROUTE](measurements/pulse/pulse-map-85.png)|回到 25 米以内持续至少 10 秒后解除，不请求振动。再次确认新的偏航才会再提醒。|

字段每次从正常状态转为已确认偏航时读取设备设置。支持振动、振动开启且可读取的勿扰标志未开启时，请求一次 400 毫秒短振动。这是待实测的初始选择。Forerunner 对振动模式有限制，实际时长与强度以手表为准。持续偏航、同一次偏航中暂停恢复或失锁重获都不重复请求。读取设置或调用接口发生可捕获异常时，保留视觉提醒，本次不重试。字段重载后需重新确认，无法跨进程去重。

字段初始化时处于等待状态。有开始或恢复回调，或收到 ON 状态，才启用导航。计时状态暂时缺失时沿用回调状态。收到 OFF 时清空路线匹配和爬坡状态，保留地图预览。暂停和停止状态仍可保留先前的路线进度。接口参见 Garmin 的 [Activity](https://developer.garmin.com/connect-iq/api-docs/Toybox/Activity.html)、[DeviceSettings](https://developer.garmin.com/connect-iq/api-docs/Toybox/System/DeviceSettings.html) 和 [Attention.vibrate](https://developer.garmin.com/connect-iq/api-docs/Toybox/Attention.html#vibrate-instance_function)。

## 三组断网回放

在 Connect IQ SDK 9.3.0 的三个 fr255 模拟器中，分别加载[安装包内的普通地图字段](measurements/pulse/package.json)、增加日志的[诊断字段](../profile/Probe.mc)和[纯计时对照字段](../profile/control/Control.mc)。对照组依然装有 Connect IQ 字段。使用香港 HK100 The Half 约 51.71 公里路线的真实地形和道路，612 块地图。取[十处偏航测试](nav-trials.md)的第一处，约在第 790 米。沿线段法线模拟两次往返，每秒横移 3 米，最大偏离 72 米。时间、移动和海拔为合成数据，请勿按偏移位置实地行走。

- 第 13 秒手动分圈。第 17 秒偏离 51 米，在确认前的第 26 秒暂停，第 35 秒恢复。第 45 秒[仍在重新计时](measurements/pulse/pulse-map-45.png)。第 71 秒回到 24 米。
- 第 105 秒再次偏离 51 米，第 142 秒回到 24 米。第 163 秒停止并保存。回放输入在暂停及保存后仍继续，便于检验字段是否重置。
- 每组每秒截取一帧屏幕，另以 4 Hz 采集模拟器内存状态栏。逐帧比对 PAUSED、OFF 前缀及 ON ROUTE 的文字像素，避免把黄色 READY 当作报警。记录首次检出时间，实际切换时刻位于相邻样本之间。
- 第一轮有样本较计划偏离 2.614 秒，超过 1 秒上限，排除出计时分析。保留首帧 READY 作识别回归。复测使用相同的计划和容差，避开其他容器的清理工作。

## 复测结果

三组起播相差 53 毫秒，全部 1,956 次状态栏采样与计划的最大偏差为 184 毫秒。下表按起播后的经过秒数列出首次检出画面的时刻。[完整统计](measurements/pulse/report.json)保留所有待核项。

|字段|第一次偏航|第一次返回|第二次偏航|第二次返回|状态栏最高读数|
|---|---:|---:|---:|---:|---:|
|普通地图|51.978|81.959|120.963|152.959|119.3 kB|
|诊断地图|52.011|82.999|122.018|152.994|121.1 kB|
|纯计时|无地图|无地图|无地图|无地图|5.3 kB|

[诊断日志](measurements/pulse/probe.csv)显示，两次偏航分别累计约 16.009 和 15.992 秒，各调用一次振动接口并正常返回。两次返回用时约 10.963 和 10.007 秒。中途暂停的 8 次定位和停止时的 1 次定位均未累计确认时间。之后 5 次等待计时的定位均无路线进度、偏航或振动。普通字段可核对[第二次偏航](measurements/pulse/pulse-map-125.png)和[第二次返回](measurements/pulse/pulse-map-156.png)画面，程序未写入振动诊断。

诊断字段共接收 169 次有效定位，最长间隔 1.091 秒。只计原厂计时运行中的 155 次，回调开始至绘制结束 P95 为 26 毫秒，最大 68 毫秒。该值未覆盖卫星接收和物理屏幕刷新。诊断字段普通预算 258,496 字节，内部采样最高 125,296 字节。普通地图字段的 652 次读数来自[模拟器状态栏](measurements/pulse/status.png)，可按[采样序列](measurements/pulse/samples.json)核查。两种方法都可能漏掉瞬时峰值。

### 原厂记录仍待核实

- 三份 FIT 均通过 CRC 和两套解码器检查，手动分圈、暂停、恢复、停止的顺序与操作表一致。净计时比操作表长 0.930 至 1.025 秒。活动里程均为 303.82 米。
- 普通、诊断、纯计时三组分别只有 26、28、27 个计时内定位记录。三组各有 16 个超过 5 秒的间隔。最长间隔均为第 35 至 57 秒，期间计时运行，两端位移约 3 米。诊断字段同期仍收到定位。对照组也出现相同间隔，当前无法确定原因，更不能据此认定真机记录完整。
- 三组末圈终点距输入终点约 0.01 米，但活动摘要终点均与第一圈终点重合，距末圈分别为 32.96、35.96、35.96 米。三组都没有心率与步频。原厂无字段基线、自动分圈、Garmin Connect 同步、真机连续 10 小时和电量测试均待完成。

[模拟器单元测试](measurements/pulse/simulator.log)共 22 项通过。包括模拟设备允许振动时的实际接口调用、关闭振动、读取设置失败、请求抛出异常后地图仍可用，以及暂停和失锁期间不重复提醒。开关与异常分支使用测试替身。沿线加速模拟 36,001 次定位无偏航误报。扩展测试池的 5,151 帧绘图 P95 为 11 毫秒，不能用来判断普通预算峰值或实际续航。

## 真机如何复核

1. 在安全开放场地按[现场观察说明](nav-trials.md)记录视觉提示。用同一块表和相同的原厂运动设置，另做一次完全不加载字段的活动。记录固件、地区、GPS 设置和运动类型，保留原始 FIT。
2. 单独测试振动开启、关闭、勿扰，分别填入 [CSV](detour-template.csv) 的 `vibration_setting` 列，取值为 `on`、`off`、`dnd`。把实际感到的次数写入 `vibrations`，有振动时将首次时间写入 `first_vibration_s`，与屏幕观察共用从活动起点算起的经过秒数。确认没感到才填 0。未观察或无法排除分圈、通知等原厂振动时三格都留空，另记原因。
3. 使用 `python -m tools.detour_review build/detours.csv`，看 `vibration` 中每行的疑点。观察到的振动不会增加视觉检出次数。关闭或勿扰时有振动、沿线或失锁期间振动、开启后漏振或重复、与屏幕次数不符、首次超出 15 至 20 秒窗口都会单列。户外批量检查也会按活动编号列出这些疑点。中途暂停会重置确认时间，单独记录这类试验，不混入连续偏航的成功率。
4. 核对原厂手动与自动分圈、暂停、恢复、心率、定位、保存、同步和耗电。还需验证切到其他数据页、重新加载字段、勿扰切换和设备升级后的表现。仅凭 FIT 不能证明手腕感到振动。

## 复算和重跑

按 README 安装制图依赖和两套 FIT 解码器 `fit-tool==0.10.0`、`garmin-fit-sdk==21.225.0`。用 `make hk` 准备固定的 `build/hk/route.gpx`。把配套证据压缩包解压到空目录 `build/pulse`，以下命令在项目根目录执行。分析器保留待核项时返回 1，应查看报告中的 `issues`。

```bash
(cd build/pulse && sha256sum -c SHA256SUMS)
python -m tools.pulse_trial build/pulse --screens build/pulse/again \
  --html build/pulse/review.html > build/pulse/review.json
cmp docs/measurements/pulse/report.json build/pulse/review.json
cmp build/pulse/report.html build/pulse/review.html
diff -qr build/pulse/screens build/pulse/again
```

重新采集时准备 README 中的 SDK、模拟器镜像和 Docker。制图缓存首次缺失时先去掉 `--offline` 让工具下载，再用离线模式复核。重新构建的签名、数据源版本、程序摘要及实测用时可能变化。采用新目录，等待其他编译与容器清理完成后再起播。

```bash
bash tests/simulator.sh --hk-navigation
python prepare.py build/hk/route.gpx --offline --target both --build --output build/pulse-release
bash tools/control-build.sh
python - <<'PY'
import json
from pathlib import Path
from tools.diagnostic_build import build_profiles
report, = Path('build/pulse-release').glob('FR*/report.json')
build_profiles(Path('build/pulse-profile'),Path('build/hk/route.gpx'),json.loads(report.read_text()))
PY
bash tests/dwell_sim.sh build/pulse-new build/pulse-release/FR*/field.prg \
  build/control.prg --pulse build/pulse-profile/probe.prg
```

新采集可能出现从未校准的状态栏图案。检查 `screens/status.png` 和 `screens/samples.json`，保留未知项，不能按最接近的数值填补。证据包内的 FIT 仅供模拟器复核，请勿上传 Garmin Connect。
