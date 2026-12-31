# 原厂活动共存 · 合成心率与步频回放

本次检查模拟器接收和保存运动数据的过程，使用[香港固定路线](v04.md)的一段真实几何。所有时间、心率、步频和速度均为人工生成。没有连接实体手表、心率带或 Garmin Connect。不要将合成文件当作个人运动记录上传。

## 复测方法

使用普通版 fr255 的整页数据字段。前三个程序分别在独立断网模拟器运行。第四个程序单独查看字段收到的传感器数据，仅用于模拟器合成测试。下列命令在仓库根目录运行，make hk-build 会更新 build 中的固定路线资源。

```sh
python -m pip install fit-tool==0.10.0
make hk-build
python -m tools.heart_replay
bash tools/profile-build.sh --fault
bash tools/control-build.sh
bash tools/profile-build.sh --sensors
python tools/activity_fit.py build/hk/synthetic-heart.fit --heart
```

- 普通地图字段使用 build/field.prg。本次使用上一轮同一香港路线离线打包的普通 field.prg，大小 653,068 字节，自动裁剪和 make hk-build 的固定裁剪略有差别。
- 故障字段 build/fault.prg 在第十二次定位后的下次分块加载时抛出可捕获异常，详见[计时降级](fallback.md)。
- 纯计时字段 build/control.prg 不加载地图。它仍为 Connect IQ 数据字段，真机无字段原厂对照须另外完成。
- 诊断字段 build/sensors.prg 在地图字段 compute 后记录系统计时、当前心率、当前步频和地图对象是否仍存在。程序没有订阅额外传感器。仅在模拟器使用合成输入，日志包含传感器值。

在 Simulation → Activity Data 中选择 FIT/GPX Playable File，打开 build/hk/synthetic-heart.fit。输入共 401 个定位点，5 m/s，每秒一条，持续 400 秒。心率以每秒 1 bpm 从 100 升到 160 再回落，步频原始值从 80 至 89 每 20 秒变一次。输入只有一个结束圈，没有暂停或手动分圈。

前三组先播放再启动计时，约第 50 秒暂停，约第 61 秒恢复，继续播放。第 361 秒手动分圈，约第 394 秒停止并保存。将原厂输出文件分别复制到 build/hk/hr-normal.fit、hr-fault.fit、hr-control.fit。先检查事件，再比较数值。以下命令以普通字段为例。

```sh
python tools/activity_fit.py build/hk/hr-normal.fit --pause --lap --auto-lap --heart --after 20
python -m tools.compare_heart build/hk/synthetic-heart.fit build/hk/hr-normal.fit --after 20
```

## 口径

1. 先验证 FIT 的 CRC、单活动结构和计时事件顺序。按计时窗口过滤记录，暂停期间的数据不计入统计。计时窗口两端都包含，事件时间戳按秒量化。全段和第 20 秒起的统计分别保留，后者便于核对故障发生后保存的数据。
2. by_time 按首次启动后的墙钟秒数对应输入下标，保留暂停期间已播放的时间。by_position 在该秒前后 3 秒内搜索相距不超过 1 米的唯一位置。完全不使用心率和步频挑选匹配点。offsets_s 是位置匹配到的输入秒数减墙钟秒数。
3. 未匹配位置、通道缺失、非正值单独统计。exact 仅计算原始值相等的记录，mae 和 max_error 为正值样本的平均和最大绝对差。步频比较使用 FIT 原始 cadence 值，不自行转换为每分钟双脚总步数。未记录的输入秒数不插补。
4. 输入点数与原厂保存的 record 数可能不同。即使每条已保存记录都精确匹配，也不能说明每秒都完整写入。读取字段、保存 FIT、实际传感器准确性及 Garmin Connect 同步需要分别判断。

## 实测结果

**字段收到了合成心率，模拟器保存的 FIT 没有有效心率或步频记录。** 本轮未通过传感器保存验收。三组均为 SDK 9.3.0 断网 fr255 模拟器，不代表真机。

|组别|计时秒|位置记录数|最大计时位置间隙|心率 / 步频样本|距离自动圈|
|---|---:|---:|---:|---:|---:|
|普通字段|384.047|151|4 秒|0 / 0|1,609.34 m|
|故障字段|384.145|150|4 秒|0 / 0|1,609.34 m|
|纯计时字段|383.963|152|5 秒|0 / 0|1,609.34 m|

三组 CRC 均通过，均有 4 个计时事件，按顺序记录了距离自动圈、手动圈和结束圈，圈次时间、圈数和分圈合计检查通过。所有已写入位置均能在输入中找到唯一匹配点。故障组在第十二次有效定位后触发了一次预定异常，观测到 MAP OFF，第 20 秒起仍有 142 条在计时窗口内的位置记录。由于三组传感器样本均缺失，无法判断异常对心率保留的影响。不能将缺失数据当作误差为零。上面带 --heart 的单文件命令和按位置比较命令在本轮结果上均应返回 1。

第四组运行 `monkeydo build/sensors.prg fr255`，使用同一输入先播放再计时，播放至约第 87 秒暂停数据源，再停止并保存。日志中 87 次带定位的 compute 回调均保留了地图对象，87 个心率值与合成输入前 87 点逐一相同，最大回调间隔 1,121 ms。接口 currentCadence 先后显示 161、163、165、167、169，同期输入 cadence 原始值为 80、81、82、83、84。此处仅报告观测差异。该组保存的 FIT 共 41 条 record，同样未检出心率或步频。由于暂停的是数据源，未将该组的计时及间隙与前三组比较。

### 独立解码复核

```sh
python -m pip install garmin-fit-sdk==21.225.0
python -m tools.fit_crosscheck build/hk/synthetic-heart.fit build/hk/hr-normal.fit build/hk/hr-fault.fit build/hk/hr-control.fit build/hk/hr-sensors.fit
```

两套解码器均读到输入 401 个心率值和 401 个步频值。四份输出文件的记录数和圈数也一致，均没有可用的 record.heart_rate 或 record.cadence。交叉检查命令只核对解析结果是否一致，不作验收判定。原始 FIT 与传感器日志留在本地，仓库只保存合成样本摘要和相对时间。

- [三组活动、分圈和匹配摘要](measurements/heart-fit.json)
- [合成传感器回调记录](measurements/heart-callbacks.csv)
- [双解码器摘要](measurements/heart-check.json)，顺序与命令输入一致。

下一步须按[户外对照流程](outdoor.md)使用同一块普通版手表，分别在完全不加载字段和启用普通地图字段的原厂活动里记录心率。不要在真机上运行诊断及故障夹具。保留原始 FIT，分别核对 record 与 Garmin Connect 的实际记录。本次没有改变普通字段、活动权限或固件。
