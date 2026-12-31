# 为什么终点误差只有 23.87 米也需要复核

在同一份香港往返 GPX 上，只改变首次手动分圈的位置，**四份模拟器 FIT 的活动摘要终点都跟随首圈终点变化，逐点记录却都延续到真正的输入终点附近**。近处分圈的两份摘要离终点 23.87 米，按 30 米检查都不会告警。[此前四圈试验](laps.md)只覆盖了相差 160 米以上的情况。

这组结果说明，用位置误差筛查活动时，还应检查摘要与分圈的关系。没有证据表明终点偏差由地图字段造成。模拟器内部写入机制和普通版 FR255 真机表现仍不确定。

## 同一条路线，只改变分圈时刻

四台断网的 Connect IQ SDK 9.3.0 模拟器各回放一次，使用[上一轮的普通地图和纯计时字段](transition.md)。两种字段都运行 Connect IQ。输入来自 TrailArc 的香港 HK100 The Half 公开 GPX，在路线第 351 至 450 米之间往返，时间、停留及固定海拔为合成数据。道路与山径 © [OpenStreetMap 贡献者](https://www.openstreetmap.org/copyright)，ODbL。地形来自 AWS Terrain Tiles Skadi。

第 8 秒到达路线第 375 米，停到第 18 秒。第 43 秒到达路线第 450 米，停到第 49 秒。第 82 秒回到出发点，第 88 秒停止，约 0.4 秒后保存。每份活动只按一次手动分圈，全程不暂停。四份 GPX 输入的散列相同，起播最大相差 9 毫秒。分圈时刻按起播后的主机操作计划列出。

|按键时刻和字段|末条定位距输入终点|末圈距输入终点|摘要距输入终点|分圈后计时|分圈后位置数|后续圈里程|
|---|---:|---:|---:|---:|---:|---:|
|13 秒，地图|0.01 m|0.01 m|23.87 m|75 秒|15|186.84 m|
|13 秒，纯计时|0.01 m|0.01 m|23.87 m|75 秒|15|186.84 m|
|46 秒，地图|0.01 m|0.01 m|96.98 m|42 秒|8|106.39 m|
|46 秒，纯计时|0.01 m|0.01 m|96.98 m|42 秒|9|106.39 m|

[详细复核数据](measurements/endpoint/report.json)中，近处两组分圈之后的定位最远都离首圈终点 73.83 米。每份 FIT 的末条位置均与末圈终点完全重合，首圈终点与活动摘要终点也完全重合。四组均通过 CRC 和双解码检查，手动分圈、停止都能配对，两个圈的时间和里程合计一致。四组按表格顺序，FIT 记录的手动分圈时刻分别为 13、14、48、46 秒，从各自的首次计时事件算起。GPX 在启动计时后约 0.4 秒起播，事件时间戳为整秒，实际按键记录见报告。

|同一时刻|近处分圈地图|远处分圈地图|
|---|---|---|
|第 13 秒|![近处分圈](measurements/endpoint/near-map-13.png)|![远处组尚未分圈](measurements/endpoint/far-map-13.png)|
|第 46 秒|![近处组已分圈](measurements/endpoint/near-map-46.png)|![远处组分圈](measurements/endpoint/far-map-46.png)|
|第 85 秒|![近处组回到出发点](measurements/endpoint/near-map-85.png)|![远处组回到出发点](measurements/endpoint/far-map-85.png)|

画面只能辅助核对位置，分圈证据来自独立按键记录与 FIT。每份文件有 8 至 9 处超过 5 秒的定位间隔，均没有有效心率和步频。[内存状态栏](measurements/endpoint/status.png)每组采样 352 次，地图组最高 119.1 kB，计时组最高 5.3 kB。仍需真机实测和原厂无字段对照。

## 50 公里合成对照

[长测生成器](../tools/long_fit_test.py)在直线上按里程前进 25,488 米再折返，终点在起点以东约 976 米。两份 FIT 各有 50 圈、36,001 个位置、十小时净计时和一次 10 秒暂停。两个输入的逐点记录、分圈、起终点标记和操作表相同。每份文件 686,387 字节，重新生成后逐字节比较，只有摘要终点经度的两个字节及文件末尾两个校验字节不同。

|对照|摘要坐标取自|末条定位与末圈距离|末圈与摘要距离|较早圈提示|
|---|---|---:|---:|---|
|正常样本 last|第 50 圈|0.00 m|0.00 m|无|
|异常样本 first|第 1 圈|0.00 m|23.97 m|有|

[合成对照结果](measurements/endpoint/long.json)保留两份活动的来源告警。两组位置记录最长间隔均为 1 秒，52 项现场操作输入均与 FIT 事件配对。异常组第一圈之后还有 49 圈、49,000 米里程和 35,280 条定位。到停止经过 35,290 秒，扣除暂停后 35,280 秒。该实验只验证本地复核工具。参考 GPX、操作表、传感器及 FIT 均为合成，未进行十小时手表运行或任何实测耗电。

合成对照包的 `review.html` 可离线查看。将该包解压到项目内的 `build/endpoint-long`。在项目根目录重新生成时，报告写完会提示核对较早圈。不要将这些文件上传到 Garmin Connect。

```sh
d=build/endpoint-long
python -m tools.lap_report "$d/last/synthetic.fit" "$d/first/synthetic.fit" --check-summary --html "$d/check.html"
```

## 怎样检查自己的 FIT

在装好 `fit-tool==0.10.0` 的项目根目录运行。只读原件，不补点、不更新活动坐标。输出使用相对时间和距离。

```sh
python -m tools.activity_fit field01.fit --check-summary > check.json
python -m tools.lap_report stock01.fit field01.fit --check-summary --html ends.html
```

- `--check-summary` 在发现摘要终点只与较早分圈重合时，写完报告返回 1。没有该选项时仍显示证据，保持原有退出规则。单独加 `--markers` 仍按 30 米检查独立实测标记。单次 JSON 命令需在 `--markers` 后传入文件名，网页命令使用同名 GPX。
- [批量户外复核](outdoor.md)自动把这种情形列入 `review`。独立实测首尾标记仍然必需。此项只提示复核，不改变 1.0 验收距离阈值。
- `lap_positions` 保留所有终点坐标完全相同的分圈，比较未经舍入的解码坐标。仅当分圈终点都存在、命中了至少一个较早分圈而且没有命中末圈时，才增加 `end_trace`。若多个较早圈重合，选其中最后一次作为时间边界。没有摘要坐标、部分圈末缺失、重复经过时也匹配末圈，均不据此认定异常。没有这条提示也不能证明记录完整。
- 以匹配圈的结束时间为界，统计直到停止的经过时间、扣除暂停后的计时、后续计时内定位条数和距该圈终点最远的直线距离。排除分圈同秒记录，避免把按键之前的位置算到后面。定位条数按记录逐条计数。分圈数量或排序检查失败时只显示匹配圈号，不推断时间和位置。仅在全程分圈里程合计与活动摘要一致时给出后续分圈里程之和。
- 真实往返、环线和重复跑圈可能多次经过同一地点。提前匹配的坐标也可能只是恰好相同。请结合原始轨迹、现场标记和独立记录判断。

## 复算和重跑

按 README 安装依赖，另装 `garmin-fit-sdk==21.225.0`、`fit-tool==0.10.0`，运行 `make hk` 准备原始香港路线。将证据包解压到空目录 `build/endpoint-review`。模拟器 FIT 请勿上传 Garmin Connect。分析器会常规保留记录告警，所以下面的复算预计返回 1。

```sh
set -e
d=build/endpoint-review
(cd "$d" && sha256sum -c SHA256SUMS)
status=0
python -m tools.endpoint_trial "$d" --screens "$d/review" --html "$d/review.html" > "$d/review.json" || status=$?
test "$status" -eq 1
cmp "$d/review.json" docs/measurements/endpoint/report.json
cmp "$d/review.html" "$d/report.html"
diff -qr "$d/screens" "$d/review"
python -m tools.long_fit_test --endpoints > "$d/long.json"
cmp "$d/long.json" docs/measurements/endpoint/long.json
```

重采时需 Docker、SDK 和香港地图普通字段。把 ReturnGuard 包中的 `field.prg` 放到 `build/map.prg`。计时对照只供模拟器使用。

```sh
bash tools/control-build.sh
bash tests/dwell_sim.sh build/endpoint-new build/map.prg build/control.prg --endpoint
```
