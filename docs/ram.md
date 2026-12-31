# 普通地图字段的内存读数

使用普通版 FR255 的整页地图字段，在安全地点暂停原厂运动。如果暂停后仍能查看整页地图，观察屏幕下半部的两行小字。建议由同行观察员记下读数。恢复计时后读数隐藏。按键、暂停、分圈和 FIT 保存由原厂运动处理。

|项目|含义|
|---|---|
|RAM|本次字段实例自加载或重置后，已观察到的最高内存用量，单位为字节 B|
|N|成功读取内存的累计次数，包括暂停时的采样。这个数字和 GPS 点数、运动秒数不同|
|黄色 RAM|已观察到超过 209,920 B，也就是 205 KiB，或者读数不可用|
|RAM --|读数不可用。不可把旧值或零当作本次完整记录|

计时开始前可能已有读数。更换活动、重置、退出或重新加载字段后计数可能重新开始。原厂暂停菜单有可能遮住地图，或者暂停期间不再刷新字段。遇到这些情况请保留“未测”状态，不必为了获取读数而改变记录方式。本功能未在实体 FR255 验证。

## 现场复核

1. 只在地图组或长测组采集。用[空白表格](ram-template.csv)为每次活动创建同名文件，例如 `field01.ram.csv`，与 `field01.fit` 一起放在本地。
2. 从首次启动计时起算，包含暂停时间。记录看到读数时的经过秒数 `at_s`、RAM 的字节数 `used_bytes` 和 N 的次数 `samples`。不要附加单位，不可用的 RAM 填 `--`。不要使用模拟器状态栏的 kB 数字。
3. 在既定暂停点记录，例如密集路网、换块、折返或定位恢复后。保留现场记录和照片，注明当时页面是否可见。如果观察到字段退出、重载或画面异常，请另记现象和发生时刻。

```sh
python -m tools.ram_check build/outdoor/field01.fit
```

命令需要 `fit-tool==0.10.0`。同名文件也会被[户外批量复核](outdoor.md)自动读取，结果位于 `fit.field_memory`。无字段基线不可附带地图字段内存表。没有读数表时不做这项判定。

- 每条读数与已恢复的 FIT 暂停窗口配对，起止各留 2 秒误差。没有对应窗口或同时匹配多个窗口需要复核。停止后再保存的等待时间不作为一次有恢复的暂停。
- 计数没有增加、最高值下降、读数不可用、超过上限都会列为待核查项。单独命令遇到告警返回 1，输入格式不合法返回 2。超过上限的读数即使无法配对也会保留。未超限不代表内存验收通过。
- 读数只是累积最高值。两次观察之间的计数差可以帮助复核采样是否继续，不能据此确认采样均匀或画面刷新正常。

## 实现与盲区

[字段实现](../field/Field.mc)在处理原厂运动回调后和地图绘制返回后调用 [System.getSystemStats().usedMemory](https://developer.garmin.com/connect-iq/api-docs/Toybox/System/Stats.html#usedMemory-var)。采样频率取决于 SDK 的回调与刷新。一次计算和一次绘制各采一次。统计模块只保留两个数字和可用状态，不保留坐标序列，不写磁盘或 FIT，不申请新权限。暂停页绘图抛出可捕获异常时停用该模块，地图仍可继续工作。

分块加载中途、释放前、暂停文字绘制和两次调用之间的短暂分配可能未被捕捉。采样本身也需要分配对象并耗时。此读数不能代替内存曲线、长时间稳定性或耗电对照。虚拟机强制退出和不可捕获的错误仍须单独核查。

## 断网模拟器对照

**两次暂停都可见读数，恢复后读数消失。原厂活动净计时对照未通过。** 香港 51.71 公里地图使用相同的 GPX、DEM 和 OSM 缓存，均通过 612 个分块检查。SDK 9.3.1 编译的新版普通字段为 668,604 字节，比上轮增加 2,000 字节。程序使用临时开发签名，只供短途验证。

|首次暂停|第二次暂停|第二次恢复后|
|---|---|---|
|![RAM 121432 B](measurements/ram/meter-map-31.png)|![RAM 122776 B](measurements/ram/meter-map-120.png)|![恢复跟随](measurements/ram/meter-map-134.png)|

在两个断网 SDK 9.3.0 模拟器分别加载新版和[旧版地图字段](measurements/ram/meter-control-120.png)。从香港路线 6,700 米处开始，每秒前进 4 米，生成 152 个位置，输入海拔固定为 200 米。时间和速度为合成。开始计时约 0.4 秒后播放，计划在播放第 13 秒手动分圈，26–35、115–125 秒暂停，144 秒停止并保存。

|复测指标|新版|旧版|
|---|---:|---:|
|稳定暂停帧检出 RAM 字样|13/13|0/13|
|稳定运行帧检出 RAM 字样|0/115|0/115|
|稳定运行帧红点和箭头可见|115/115|115/115|
|状态栏采样次数|576|576|
|状态栏最高读数|118.7 kB|117.6 kB|
|计时内有效定位|39|35|
|最长定位间隔|5 秒|6 秒|
|按操作表计算的净计时|125.383 秒|125.404 秒|
|FIT 活动摘要净计时|127.412 秒|127.413 秒|
|净计时差值|+2.029 秒|+2.009 秒|

- 新版在活动开始后 31.484 秒和 120.486 秒的[实测抄录](measurements/ram/meter-map.ram.csv)分别为 121,432 B、122,776 B，N 分别为 122、300。[两次均对应 FIT 暂停](measurements/ram/ram.json)。第二次的 119.90 KiB 只代表当时已采得的最高值，停止时没有再次读取。按原始显示单位报告[状态栏图案](measurements/ram/status.png)，[每秒四次的计划采样](measurements/ram/samples.json)最大实际间隔为 615 和 609 毫秒。状态栏与字段内部读数的取样时刻和方式不同。
- 两份 FIT 均通过 CRC 和双解码。手动圈、两次暂停、两次恢复及停止共六个操作逐一匹配，分圈计时及距离合计一致。两次暂停的 FIT 整秒事件间隔都是 8 秒和 9 秒，操作表约为 9 秒和 10 秒。两版净计时差均超过 2 秒，旧版累计暂停差为 −2.010 秒也超限。保留[全部告警](measurements/ram/report.json)，无法仅凭这一轮确定产生原因。旧版第 67–73 秒有一个定位长间隔，不能由此断言新版改善了记录。
- 两份文件都没有心率、步频或距离自动圈。活动摘要终点都只与首圈重合。本轮两组都运行地图字段，无法代替原厂无字段基线。A6、A7 和 A8 继续待验。
- 第一次配对中旧版第一次暂停指令较计划晚 511 毫秒，超过 500 毫秒容差，排除该轮。保留两份 FIT、操作日志、程序校验值及部分画面于证据包的 `excluded/`。重启两个模拟器后使用原程序重新采集，复测起播相差 4 毫秒。
- 扩展测试模式另行执行，[19 项字段测试通过](measurements/ram/field-tests.txt)。其中包含连续 72,000 次模拟读数、超限、读数失败、绘图异常、暂停恢复和重置。香港路线回放三遍共 5,151 帧，定位注入至绘制返回 P95 为 10 毫秒，换块帧最长 525 毫秒。此项使用扩大的测试内存池，未测真实屏幕刷新或十小时运行。

## 重做实验

在仓库根目录准备[香港路线原始 GPX 和制图缓存](v07.md)，安装项目的 Python 依赖、`fit-tool==0.10.0`、`garmin-fit-sdk==21.225.0`。复算时解压证据包到 `build/ram`，保留子目录。模拟器 FIT 只用于离线分析，请勿上传到 Garmin Connect。

```sh
# 上述样本有累计计时告警，先输出证据再以 1 退出。
status=0
python -m tools.meter_trial build/ram --screens build/ram/check > build/ram/check.json || status=$?
test "$status" -eq 1
python -m tools.ram_check build/ram/meter-map.fit > build/ram/readings.json
python -m tools.meter_report build/ram build/ram/check.html
cmp build/ram/check.json docs/measurements/ram/report.json
cmp build/ram/readings.json docs/measurements/ram/ram.json
cmp build/ram/check/samples.json docs/measurements/ram/samples.json
cmp build/ram/check.html build/ram/comparison.html
```

重新采集需要 Linux、Docker 和[固定 SDK 测试镜像](../tests/simulator.sh)。下列示例中的两个 PRG 分别从新版和[上轮箭头版](ahead.md)的香港 ZIP 解压，两者都用普通字段预算。将路径替换成实际文件位置。新目录须不存在。两次重启间回调数量、定位秒数和截图时间会变化，请勿复用其他轮次的抄录。

```sh
python prepare.py build/hk/route.gpx --offline --build --output build/ram-package
bash tests/dwell_sim.sh build/ram-new build/new/field.prg build/old/field.prg --meter
python -m tools.meter_report build/ram-new build/ram-new/comparison.html
make hk-nav
```

[复核脚本](../tools/meter_trial.py)核对 GPX、程序校验值、两组起播差、操作和采样时间、FIT 独立性、CRC、两套解码器和两次暂停恢复。每个有效位置要求在整条输入中仅有一个距离不超过 1 米的点。两个文件名中的 `map` 和 `control` 分别指新版与旧版地图字段。复算时需另外把程序散列与各自安装包报告核对。重采遇到未识别的状态栏图案时保留原图并停止给出最高值。出现累计计时、画面或读数告警时，采集脚本写入报告后返回 1。只有同批证据复算时才预期文件完全相同。

- 第 29–34 和 118–124 秒作为稳定暂停窗口。第 4–25、38–114 和 128–143 秒作为稳定运行窗口。取每秒一帧比对中心红点、箭头区域和白色 RAM 字样。其余画面仍在原始证据包内。画面检查只对固定模拟器字体与配色有效。
- [文字匹配参考帧](measurements/ram/calibration.png)和[状态栏图案](measurements/ram/status-reference.png)从第一轮提取，测试结果使用独立复测帧。RAM 文字匹配不识别数字，字节数和 N 由人工从暂停截图抄录。截图时刻从按下启动开始计，含暂停。
- 道路及山径 © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)，ODbL。地形来自 [AWS Terrain Tiles Skadi](https://registry.opendata.aws/terrain-tiles/)。
