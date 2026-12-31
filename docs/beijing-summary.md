# 北京中心城分圈与心率复核

**模拟器中，只看活动摘要会误判轨迹和心率。** 两轮共 16 份 FIT，手动分圈的 12 份摘要终点全部落在首圈终点。此后每份文件仍有 11 至 24 条计时内定位。其余 4 份不分圈，摘要终点均与唯一一圈的终点重合。

## 先在手机上看

用浏览器打开 **FR255-BJ-Summary.html**。选「不分圈」再选「第 13 和 46 秒」，比较末条定位、末圈终点和摘要终点。默认展示第一轮模拟器样本，按钮会清空已选文件。页面不需要网络，也可以单独选择一份从 Garmin Connect 导出的原始 FIT，在本地检查，无需上传。

实地短测选一条起终点不同、不会绕回首圈终点的路线。用同一块表、同一运动模式、相同记录和自动分圈设置，分别跑一趟原厂无字段和一趟加载地图字段。在相同地标分圈，独立记录实际终点，保存并同步两次活动。从 Garmin Connect 导出原始文件，解压后选入离线页。可加[独立起终点 GPX](beijing-markers.md)。还需按[验收清单](acceptance.md)测试自动分圈、暂停恢复、心率连续性和长时耗电。

## 四种分圈安排

[中心城二米版](beijing-center.md)与纯计时字段使用同一条 GPX。取北京 OSM 步道 496874403，从沿线 300 米处开始，按每秒 6 米生成时间轴，用 Skadi 填入高程。前 78 秒计划行进 468 米。底图和路径来自真实数据，速度和按键由模拟器生成。两轮均启动八个相互隔离、断网的普通版 fr255 模拟器，起播时刻最大差分别为 1 和 11 毫秒。每次都不暂停，第 78 秒停止并保存。

下表为末圈与活动摘要终点的直线距离，单位为米。输入秒是坐标在一米范围内唯一匹配的 GPX 点序号，从零开始。按键时间、FIT 事件时间和定位点时刻可能各不相同。

|手动分圈计划|摘要匹配输入秒|首轮纯计时|首轮地图|复测纯计时|复测地图|
|---|---:|---:|---:|---:|---:|
|不分圈|77 或 78|0|0|0|0|
|第 13 秒|12|321.79|317.07|321.79|317.07|
|第 46 秒|45|183.18|183.18|189.02|189.02|
|第 13 和 46 秒|12|321.79|321.79|317.07|321.79|

例如，首轮地图字段只在第 13 秒按键时，FIT 的分圈时间相对计时起点为 14 秒，坐标匹配第 12 秒输入，末圈结束在第 77 秒输入。两次分圈时第二圈终点匹配第 45 秒，摘要仍指向第 12 秒。

- 16 份文件均通过 CRC、Garmin FIT SDK 和 fit-tool 双解码检查。每份计时内有 29 至 31 条定位，最长间隔 4 秒，末条定位距末圈终点 0 至 5.99 米。逐圈计时和距离之和分别与活动总计时、总距离一致。活动时间戳与末圈时间戳相同，地理范围是全部圈次的外接矩形。
- FIT 净计时 78.360 至 78.406 秒，里程 513.61 或 520.57 米，均高于计划值。内部加总一致只能说明文件内数值相符，实际里程精度仍需另测。
- 15 份摘要最高心率为 1，另 1 份没有正值。全部 16 份的逐条记录都缺少心率与步频。此前[200 秒中心城回放](measurements/beijing/center/test/report.json)中的地图组甚至有平均 65、最高 192 的摘要值，逐条心率仍然缺失。离线页将摘要、圈次与计时内正值样本分开显示，数值大于零也不能保证生理读数可信。
- 每份活动从模拟器状态栏读取 312 次，地图字段共 2,496 次，最高显示 119.7 kB，纯计时为 5.3 kB。短时抽样可能漏掉瞬时峰值。

**仍不能判定 A6 通过。** 纯计时对照同样加载 Connect IQ 字段，未加载程序时模拟器的 Activity Data 入口不可用。以上结果限于 Linux 模拟器 9.3.0，地图程序来自 SDK 9.3.1 导出的 86.80 MB 安装包。另行尝试启动 9.3.1 模拟器时，程序在加载字段前退出，未获得跨版本数据。尚未验证真机是否存在同样行为。

## 复核方法

[首轮报告](measurements/beijing/summary/first/report.json) · [复测报告](measurements/beijing/summary/second/report.json)。原始证据包 **FR255-BJ-Summary-Review.zip** 内含两轮 FIT、GPX、按键与采样日志、程序和轨迹散列、状态栏采样、地图第 60 秒画面和上述 200 秒地图组 FIT。请勿上传模拟活动到个人账号。

在仓库根目录使用项目依赖，另需 fit-tool 0.10.0、garmin-fit-sdk 21.225.0，浏览器测试使用 Playwright 与 Chromium。将证据包解压到 build/summary 后执行以下命令。

```bash
(cd build/summary && sha256sum -c SHA256SUMS)
python -m tools.summary_trial build/summary/first build/check-first --demo build/check.html
python -m tools.summary_trial build/summary/second build/check-second
diff -r build/summary/results/first build/check-first
diff -r build/summary/results/second build/check-second
PYTHONPATH=. python tests/summary_browser.py build/check.html build/summary/first
python -c "from tools.activity_fit import inspect; from pathlib import Path; print(inspect(Path('build/summary/center-200s.fit'))['heart_summary'])"
```

如需新建模拟活动，先按[中心城回放说明](beijing-center.md)准备相同的程序与 GPX。下面的 Docker 入口一次启动八个实例，执行前需留出空间。此次实测使用相同的模拟器镜像文件系统、Bubblewrap 和 Xvfb 隔离运行，未复跑 Docker 入口。复核器按已发布的程序与输入散列检查，重新签名的程序需要另建对照。演示页仅接受首轮存档的八份 FIT。

```bash
bash tests/west_sim.sh build/bj-center - build/bj-center/center-run/map.gpx build/control.prg --summary
python -m tools.summary_trial build/bj-center/summary-run build/check-new
```

路网 © [OpenStreetMap 贡献者](https://www.openstreetmap.org/copyright)，ODbL，Geofabrik 北京提取。高程来源为 AWS Terrain Tiles Skadi。数据版本见[中心城制图说明](beijing-center.md)。
