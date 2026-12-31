# 普通版 FR255 真机对照记录

**当前没有真机成绩。** 先核对设备为 fr255 普通版，记录固件、地区、可用空间、构建版本和安装包散列。请在熟悉、安全且有备用导航的路线短测。若出现原厂计时异常、字段退出或无法保存，先停止长测计划，保留日志及原始 FIT。

## 现场步骤

1. 用同一设备建立两种原厂越野跑活动配置。stock 不加载地图字段，field 使用整页单个地图字段。保持 GNSS、心率、背光、自动分圈距离和每秒记录设置一致。选择足够触发自动分圈的路线。记录天气、温度和电池状况。
2. 在已知起点完成定位，确认当前位置正常后再开始计时。先完成一次距离自动分圈，再手动分圈，暂停约 10 秒后恢复。记录操作时间、经过的实地标记和任何失锁、空白、卡顿。终点停止并保存。断网测试期间保持手机断开，保存后再同步，核对 Garmin Connect 的路线、圈次、心率和活动时长。
3. 同一路线以 stock、field、field、stock 的顺序各做两次短测，每次计时至少 1 小时。检查下方报告和原始记录，排除设备设置、失锁和暂停引起的差异。出现新增的超过 5 秒空洞应查明原因。
4. 短测达标后再进行 long。满电开始，字段可见时间至少占 80%，单次计时至少 10 小时、路线至少 50 公里。记录结束时的电量和所有人工操作。还需单独核查偏航、爬坡、可读性、响应和稳定性，详见[验收表](acceptance.md)。

## 本地复核

在仓库根目录运行以下命令。原始 FIT 和 GPX 含位置及个人信息，保存在被忽略的 build 目录中。

```sh
mkdir -p build/outdoor
cp -n docs/power-template.csv build/outdoor/power.csv
python -m pip install fit-tool==0.10.0
```

按[耗电表说明](v08.md#真机耗电记录)逐行填写。活动编号只用英文字母、数字、下划线和短横线。例如编号 stock01 对应同目录的 stock01.fit 和 stock01.gpx。前者为原厂单活动原件，后者为独立测得的起终点标记，使用一个 trkseg 中首尾两个 trkpt。不要从被测 FIT 导出标记。计时秒数和公里数分别保留至秒和 0.01 公里。

```sh
python tools/activity_fit.py build/outdoor/stock01.fit --pause --lap --auto-lap --markers build/outdoor/stock01.gpx
python -m tools.outdoor build/outdoor/power.csv > build/outdoor/report.json
```

分析器验证 FIT CRC、计时顺序和单活动结构，拒绝重复文件。逐行检查心率样本是否存在、手动圈、距离圈、暂停恢复、位置间隙和首尾偏差。表格和 FIT 的计时差超过 1 秒或距离差超过 10 米时提示复核。这两个容差用于核对填写精度。检查长短测门槛时保留 FIT 原始精度。计时事件本身按秒量化，每个计时区间允许 1 秒误差。

成功解析后，若有待复核项则输出 JSON 并以状态 1 结束。先看 runs 中的 review，再核对 power 中的顺序、耗电差及每条长测记录。空列表仅表示上述自动检查未发现异常。报告不会自动确认测试次数充足、设备一致、心率完整、距离分圈准确、失锁原因、活动无丢失、同步成功或 1.0 验收通过。表格与 FIT 不符时先复核原始证据，再使用耗电统计。

## 用独立参考复核剩余爬升

新版本生成的 report.json 含 elevation.quarter_remaining_m。四个值对应路线进度 0%、25%、50%、75% 处的剩余爬升整数米数，采用与手表相同的最近样本规则。LOW RELIEF 路线仅保留诊断值，手表不显示累计值。

从 [ascent-template.csv](ascent-template.csv) 复制一份到 build 下。每条路线填写一行，使用 report.json 的 gpx 散列绑定完全相同的路线，在 reference 写明独立参考的测量来源和处理记录，最后填写四处的参考剩余爬升量，单位为米。各点按沿线水平里程定位，参考值应独立测量并保留原始高程、校正和降噪方法。

```sh
python -m tools.check_ascent build/reference.csv build/route-a/report.json build/route-b/report.json build/route-c/report.json
```

每点允许偏差取 30 米和参考值 10% 中较大者。少于三份报告、任一点超差、低起伏提示导致累计值不可用时都返回非零。工具无法确认参考数据独立性、路线是否实质重复或实际屏幕显示情况，仍需人工复核。

### 公开 DEM 交叉检查

固定样本与 Copernicus 数据已按 [v0.6 的方法](v06.md) 准备好后，选择一个新的输出目录运行下列命令。

```sh
python -m tools.compare_climbs --export build/relief-check
python -m tools.check_ascent docs/measurements/copernicus-v06.csv build/relief-check/*.json
```

第一步重新生成爬坡分页资源并读回整数编码，核对报告与资源，生成参考 CSV 及三个仅用于对照的 JSON。第二步用调整前已保存的参考值复核。当前 12 点均在两套 DEM 的差值范围内，但西班牙路线仍显示 LOW RELIEF，因此预期退出码为 1。每行列出四处打包估计值和另一套 DEM 的参考值，单位米。

|路线|手表整数资源|Copernicus GLO-30|容差内|
|---|---|---|---:|
|香港|2272、1656、1172、555|2221.02、1646.07、1165.20、556.45|4/4|
|西班牙|111、80、55、38|97.78、70.98、39.12、27.93|4/4|
|Mojstrovka|252、234、122、108|254.69、238.19、108.50、101.92|4/4|

详见[低起伏回归和反例](relief.md)。以上是两套 DEM 的交叉检查。参考值采用连续里程插值，手表取最近样本，因而与旧报告中的浮点值略有差异。Mojstrovka 的原始 GPX 高程与两套 DEM 有明显分歧。三条样本均未取得独立核准的现场爬升参考，A5 仍未通过。
