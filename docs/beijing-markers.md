# 用独立起终点核对原厂 FIT

[手机离线检查页](../tools/fit_mobile.html)支持一份或两份原始 FIT 和可选的 GPX。可先下载网页，在支持本地 JavaScript 的浏览器里断网打开。个人文件只在本地计算，不会写回原件。网页只显示相对时间和距离，不显示实测坐标。

## 北京城区短测

1. 在熟悉的路段确定两个易辨认的固定地点。独立记录两个地点的 WGS84 实测位置，或另用一台设备记录同一段行程。保留从手表开始计时到停止计时的部分。规划路线、从待测 FIT 转出的 GPX 和含进出场轨迹的记录都不能直接用作实测标记。
2. 在普通版 FR255 上分两次走相同方向，分别使用原厂无字段和地图字段。手动分圈、暂停、恢复和现场日志见[真机对照](outdoor.md)。同步后在 Garmin Connect 网页的活动详情里导出原始文件并解压。
3. 选择对应的 FIT，再选一份单段 GPX。两组共用同一组起终点，若方向或起终点不同，请分开检查。标记文件需含一个 `trkseg` 和至少两个 `trkpt`，使用 UTF-8，每个文件最多 16 MiB。只用首尾点计算距离，仍会检查中间坐标。可参考[两点格式](measurements/beijing/markers/markers.gpx)，其中坐标仅适用于西山模拟样本。
4. 分别看首条定位到起点、末条定位到终点、末圈到终点和活动摘要到终点的距离。网页按未舍入值判断是否超过 30 米。缺坐标时保留未知。页面还显示第一条定位离启动、最后一条定位离停止的时间差，按 FIT 事件时间计算，跨暂停时包含暂停时长。点「移除标记」保留 FIT，点「清空记录」同时移除标记和 FIT。

30 米是复核门槛。仪器误差、实际按键位置、计时内第一条与最后一条有效定位的时刻都会影响结果。还应核对分圈和摘要的原始坐标是否重合。[十小时合成记录](endpoint.md)中，异常摘要落在首圈末尾，距终点仅 23.97 米，页面仍保留较早分圈提示。该样本用于软件测试。

## 西山模拟器对照

复用 SDK 9.3.0 [首轮](beijing-west51.md)和[高频复测](beijing-timing.md)各两份模拟活动，使用全市加 51 公里路线的字段，纯计时对照也运行 Connect IQ。原始输入沿规划里程 33.2 至 34.2 公里移动，第 100 秒附近手动分圈，计划在第 200 秒停止。每秒一个模拟位置，[原始 GPX](measurements/beijing/timing/map.gpx)还多留了五秒回放缓冲。第 200 与 205 秒两点相距 24.763 米。下表采用[第 0 和 200 秒标记](measurements/beijing/markers/markers.gpx)，单位为米。

|轮次和字段|首条到起点|末条到终点|末圈到终点|摘要到终点|
|---|---:|---:|---:|---:|
|首轮纯计时|4.99|4.99|4.99|458.14|
|首轮地图|0.01|0.00|0.00|458.14|
|高频纯计时|4.99|4.99|4.99|458.14|
|高频地图|0.01|14.98|9.99|458.14|

高频地图组末条定位距 FIT 停止事件还有 2 秒。坐标分别对应输入第 197 秒的末条定位、第 198 秒的末圈终点、第 99 秒的活动摘要终点。这些编号指输入位置，不代表 FIT 消息时间。四份摘要均与首圈终点重合，无法据此推断真机上的字段影响。

离线示例 FR255-BJ-Markers.html 默认显示高频复测。点「第 205 秒 · 缓冲末点」只换到[另一组标记](measurements/beijing/markers/buffer.gpx)，原件完全相同。高频地图组末条和末圈读数变成 39.74 米和 34.75 米，两项都越过门槛。点「第 200 秒 · 计划终点」恢复。页面不会自动截去个人 GPX 的最后五秒。

## 本地重建

把 FR255-BJ-Markers.zip 解压到仓库内的 `build/markers`。原始 FIT、回放和两个屏幕样本均需通过散列检查。报告中 `markers` 是按计划停止的比较，`buffer` 是误用缓冲末点的比较。[数值与散列](measurements/beijing/markers/report.json)可逐项复核。运行浏览器测试需本机已有 Chromium 和 Python Playwright。

```sh
python -m pip install -r requirements.txt garmin-fit-sdk==21.225.0 fit-tool==0.10.0
python -m tools.marker_trial build/markers/west build/markers/run build/markers/rebuilt
cmp build/markers/rebuilt/report.json docs/measurements/beijing/markers/report.json
PYTHONPATH=. python tests/marker_browser.py build/markers/rebuilt build/markers/run
```

如已有十小时合成包，可给最后一条命令加 `--long build/endpoint-long`。模拟 FIT 仅用于离线复核，请勿上传为个人活动。地图数据 © OpenStreetMap 贡献者，ODbL，Geofabrik 摘录。高程来自 AWS Terrain Tiles Skadi。详见[底图来源和适用范围](beijing-relief.md)。
