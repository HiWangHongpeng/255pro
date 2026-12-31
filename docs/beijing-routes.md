# 在北京用 GPX 测试离线导航

可选[20 米等高线与本机 GPX 预览](beijing-relief.md)，下文保留 40 米版的测试结果。

本页介绍不带全市底图的小包。要同时在全市看图和沿单条路线导航，见[北京合并版](beijing-combined.md)。

**随处看地图，选[北京全市四米版](beijing-full.md)。沿指定路线看进度、偏航方向和爬坡，选路线包。** 两者都在原厂运动中添加整页数据字段。路线包按 4 米/像素绘制路线两侧各 250 米，等高距 40 米。离开覆盖区可能只看到部分底图。手表上北向上，地图自动跟随定位。预览网页的缩放和滑块仅供出发前查看。

## 先在手机或电脑上试

下载 FR255-Route-Preview.html，用浏览器打开。切换路线，点选剖面或拖动滑块，查看地图、地形高度和剩余距离。点「查看局部」放大当前位置，再点任一爬坡跳到起坡处。整页可断网使用，红点表示所选的路线里程。预览使用打包时的静态地图和高程，无需手表，界面与手表不同。

|路线包|路线长度|地图块|高程标注|爬坡数|IQ 字节|字段 PRG 字节|
|---|---:|---:|---:|---:|---:|---:|
|[环二环绿道北段](measurements/beijing/routes/ring/package.json)|8.41 km|103|0|0|71,252|105,916|
|[西山三峰连续段](measurements/beijing/routes/xishan/package.json)|16.39 km|204|47|3|127,381|254,348|
|[香港长线](measurements/beijing/routes/hk/package.json)|51.71 km|612|148|14|240,939|489,276|

- **城区**可选 FR255-BJ-Ring-Beta.iq。这是[环二环绿道关系](https://www.openstreetmap.org/relation/19799028)中 32 条连续道路，共 184 点。DEM 剖面范围 42 至 63 米。低起伏路段的累计爬升受噪声影响较大，字段显示 LOW RELIEF。两个路口经网格取整后不足三个不同的相邻端点，请留意路标。
- **山区**可选 FR255-BJ-Xishan-Beta.iq。选取[西山三峰关系](https://www.openstreetmap.org/relation/16205150)中 35 条连续道路，共 2,138 点，预计累计爬升 1,321 米。导航索引保留 1,140 点，按原始里程逐点比对最大偏移约 1 米。起点在高处，未核实进山入口、现场通行和封山情况。
- **长线**用 FR255-HK-51km-Beta.iq。沿用[香港样本](v04.md)，GPX 来自 [TrailArc 的 HK100 The Half 公开副本](https://github.com/rizafu/TrailArc/blob/22f7297b574e105bdf51a3f42718a1aac054b7ef/public/gpx/hk100-2027-56k.gpx)，预计累计爬升 2,272 米。未确认与赛事最新轨迹一致。

北京两份 GPX 是根据 [Geofabrik 北京提取文件](https://download.geofabrik.de/asia/china/beijing.html)中的步行关系生成的制图样本，未实地走过。按道路首尾节点 ID 接续，拒绝跨断点补线。北京样本 GPX 与路网 © [OpenStreetMap 贡献者](https://www.openstreetmap.org/copyright)，按 [ODbL](https://opendatacommons.org/licenses/odbl/1-0/) 提供。高程来自 [AWS Terrain Tiles Skadi](https://registry.opendata.aws/terrain-tiles/)。制图分辨率、导航索引误差和 GPS 实际精度应分别看待。不要跟随模拟偏航轨迹出行。

## 没有数据线

见[无线安装步骤](wireless-install.md)。本批路线包与全市版共用一个测试应用 ID 和签名公钥。**一次选一个版本**，更换路线会替换原测试版。路线包在手表上显示为 **FR255 Pro**，全市版为 **FR255 Pro BJ**。每个包仅面向普通版 fr255，导出清单最低固件为 25.02。还未向 Garmin 上传或在真机安装，需确认账号、地区和包体支持情况。

## 断网模拟器实测

SDK 9.3.1 原厂活动数据字段，分别从三个 IQ 提取其中的 PRG。每份回放 140 秒，按计划第 13 秒分圈、第 26 秒暂停、第 35 秒恢复，停止后保存。以 3 米/秒沿原路线移动，向一侧垂直移出 72 米，停留 12 秒再返回。偏移开始位置分别位于原路线 1,760.26、2,619.69 和 6,737.73 米处。每段偏移都按原始 GPX 中的最近线段核对，输入时间和横向移动均为模拟。51.71 公里是制图覆盖长度，本轮仅回放短段。

|西山正常跟随|偏航距离和方向|确认回到路线|
|---|---|---|
|![爬坡](measurements/beijing/routes/xishan/40.png)|![偏航](measurements/beijing/routes/xishan/340.png)|![返回](measurements/beijing/routes/xishan/448.png)|

|回放报告|首帧偏航 / 返回，约秒|状态栏最高采样|计时内定位数|最长间隔|末圈终点距摘要终点|
|---|---:|---:|---:|---:|---:|
|[环二环](measurements/beijing/routes/ring/report.json)|79.5 / 108.5|41.0 kB|27|11 秒|203.23 米|
|[西山](measurements/beijing/routes/xishan/report.json)|80.4 / 110.4|57.4 kB|43|10 秒|139.17 米|
|[香港](measurements/beijing/routes/hk/report.json)|80.3 / 109.9|115.3 kB|32|13 秒|184.22 米|

每次采样 560 帧，启动前四秒以外的每帧都有红色中心点和青色路线。每组均观察到一次 PAUSED、一次 OFF 和一次 ON ROUTE。报告中的进入时间区间取最后一帧未出现和第一帧出现的时间。内存为模拟器状态栏每秒四次读数，可能漏掉瞬时峰值。三次受控偏航样本不足以验收户外识别率、振动、定位显示延迟和断星恢复。

**记录完整性仍有疑点。** 三份 FIT 均通过 CRC，两个解码器的时序一致，可见手动分圈、暂停、恢复和第二圈，圈时和里程合计吻合。三份摘要终点均与首圈终点重合，首圈后仍各有 24、38、28 个计时内定位。环二环末条定位与末圈终点另差 14.99 米。各份超过五秒的定位间隔分别有 16、8、12 次。未改写原厂 FIT。需要在真机上以同一路线、同一记录设置对照无字段和有字段两组，独立检查定位间隔、摘要、心率、分圈、同步和耗电。

## 从自己的 GPX 生成

先按[地图管理工具](v07.md)配置 SDK、curl、Python，再安装系统 libarchive。导出 IQ 请按[个人测试签名说明](beijing.md#本地重建)设置仓库外的 CIQ_KEY 和独立的 CIQ_BETA_ID，后续更新保留这两个设置。只预览时不需要签名或 SDK。

```bash
python -m pip install -r requirements.txt osmium==4.4.0 shapely==2.2.0 libarchive-c==5.3
python prepare.py 我的路线.gpx --beijing --beta --output build/routes
```

图形界面中选择「个人 Beta · 数据字段 IQ」并勾选「使用北京全市路网提取文件」。首次读取北京 PBF、提取边界和路线所需的高程瓦片，再次使用缓存可加 `--offline`。程序保留穿过范围的道路节点引用。路线外接框含制图缓冲区必须落在提取边界内。北京以外可去掉 `--beijing`，改用 Overpass。去掉 `--beta` 时默认只预览。生成的 FR255-Pro.zip 内有 IQ、对应字段 PRG、说明、报告和预览。校验会比对清单和哈希，签名有效性仍由 Garmin 判断。程序、归档和预览均包含位置。

### 重建北京样本并复核

```bash
python -c 'from tools.beijing_build import download_osm; download_osm()'
python -m tools.beijing_route ring build/ring.gpx
python -m tools.beijing_route xishan build/xishan.gpx
python prepare.py build/ring.gpx --beijing --beta --output build/ring-test
# 在本次新建的空输出目录中仅有一条路线时使用
folder=$(echo build/ring-test/FR255-*)
python bundle.py "$folder/FR255-Pro.zip" --gpx build/ring.gpx --copy "$folder/field.prg"
python -m tools.route_viewer build/preview.html --route 环二环 "$folder" build/ring.gpx --credit '北京路网由 Geofabrik 提供。'
bash tests/beijing_sim.sh "$folder" route build/ring.gpx 1750
python -m tools.beijing_route_trial "$folder" build/ring.gpx 1750 build/ring-result
```

重复添加 `--route 名称 构建目录 GPX` 可在一页中比较多条路线。模拟器和 FIT 复核需要[北京测试环境](beijing.md#回放和复核)。西山和香港的采样目标参数分别为 2800 和 6700。最新路网可能与本次快照不同，详见各包的 inputs 校验值。已存在的 GPX 和模拟器 run 目录不会被覆盖。每个新状态栏图案都需对照 status.png 人工确认。
