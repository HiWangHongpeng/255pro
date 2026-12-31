# 北京全市离线底图

新增[全市四米版](beijing-full.md)，约 57.03 MB，郊区和城区都使用四米网格。下表保留早期三版的对照。城区也可以选较小的 **FR255 Pro BJ 增强版**。在原厂活动中添加单字段页面，定位后地图跟着人移动。无须选择 GPX。详见[没有数据线时的安装步骤](wireless-install.md)。四种导出包共用同一个个人 Beta 标识，只装一版。

|普通版 FR255 数据字段|城区增强版|全市标准版|精简版|
|---|---:|---:|---:|
|IQ 文件大小，十进制 MB|23.16|13.03|3.97|
|地图像素代表的距离|中心约 4 米，外围约 12 米|约 12 米|约 24 米|
|260 像素表盘横向范围|约 1.04 或 3.12 公里|约 3.12 公里|约 6.24 公里|
|等高距|40 米|40 米|120 米|
|地图位图数量|2,022|1,947|530|
|18 点模拟器状态栏最高读数|118.3 kB|114.8 kB|39.6 kB|
|东城模拟定位|![增强版东城](measurements/beijing/hd/bj-00.png)|![标准版东城](measurements/beijing/standard/bj-00.png)|![精简版东城](measurements/beijing/lite/bj-00.png)|
|香山模拟定位|![增强版香山](measurements/beijing/hd/bj-16.png)|![标准版香山](measurements/beijing/standard/bj-16.png)|![精简版香山](measurements/beijing/lite/bj-16.png)|

上表为首次导出的三个版本。[增强版故障保护与复测](beijing-protection.md)沿用同一套地图，该增强版安装文件名为 FR255-BJ-hd-Protected-Beta.iq。表中的旧版截图用于比较图层和细节。

## 为什么 13 MB 在城区显得粗

IQ 文件是压缩的分块底图和程序。底图只使用八种颜色，大片同色区域很容易压缩。安装占用、剩余存储和运行内存是三个不同的量。手表只按当前视野加载位图，模拟器状态栏的内存分母为 252.4 kB。实机剩余存储和单包安装上限还没有测量。

标准版将相距约 8 米的平行步道压到不足一个像素，容易看成一条。在该机型上增加地图块时，编译器报错 `Number of bitmap resources exceeds system limit of 2047`。增强版将全市底图从 256 像素块重排为 384 像素块，剩下 900 块，再用原始路网和 DEM 重绘 1,122 块城区图，另有一个应用图标。城区的 8 米间距现在约为两个像素。这个数值描述屏幕分辨率，不能推断 GPS 或原始高程的精度。

### 用同一批路网测量细节损失

统计城区增强图可进入范围内的 OSM 道路线段。对同一条线中坐标不同的相邻节点，分别按三种地图的原点和像素大小取整。两端落到相同像素时，绘图程序无法保留这段的方向和形状。

|OSM 图层|相邻节点对|精简版同像素|标准版同像素|增强版同像素|
|---|---:|---:|---:|---:|
|步道、小径、台阶、骑行道、马道和机耕道|274,987|41.61%|21.37%|4.62%|
|其余入选道路|444,156|23.53%|10.74%|1.88%|

第一组从 58,771 对降到 12,704 对。标准版中有 48,707 对在增强版中重新分开，另有 2,640 对因网格原点变化出现新的重合。重合会损失短弯细节，整条道路仍可能可见。该指标按相邻点对计数，不按里程加权，也未考虑遮挡、线宽、路网缺漏和定位误差。

[原始统计](measurements/beijing/protected-release/detail.json)与[地图报告](measurements/beijing/protected-release/report.json)的 PBF 校验值一致。重建原始数据后执行 `python -m tools.beijing_detail build/beijing/beijing.osm.pbf` 可复查。只计两端均位于详图进入边界内的节点对，过滤规则沿用制图程序。

## 到现场看什么

- 上北下南。黄色为主干路，白色和灰色为其他道路，绿色细线为步道、小径等，深绿为公园等区域，蓝色为水系，棕色为等高线。红点为定位，青点记录最近 120 次像素位置变化。暂停时不追加，切换图层后清空。
- 增强图范围约 52 × 51 公里，西界 116.095°E，东界 116.710°E，南界 39.690°N，北界 40.145°N。为显示整屏，进入图层预留约 620 米，退出预留约 524 米。底部显示 200 m 比例尺时使用增强图，500 m 时使用外围图。北京字段只自动切换和跟随，暂不支持手动缩放、平移、路名搜索和路线规划。GPX 版的偏航和爬坡提示另行构建。
- BJ PREVIEW 表示未定位时预览中轴。NO GPS 表示暂时没有可用位置。新版的 OUTSIDE BJ 表示超出网格，NO MAP 表示网格内缺少中心底图。遇到可捕获的底图异常时显示 MAP OFF 和原厂活动计时。手表活动由原厂控制，字段仅读取当前定位与计时，不创建活动或写入额外 FIT 字段。
- 首次在熟悉、开阔且安全的地方短测。先在同一活动关闭地图跑一段，再沿相同路线带地图复跑。记录路口偏差、暂停和恢复、手动分圈、耗电和卡顿。保存后对照原厂轨迹、圈数、时间、心率、终点和同步结果。不要把原型当作唯一的导航依据。

## 证据与局限

[实测文件](measurements/beijing)来自断网的 FR255 模拟器。SDK 9.3.1 导出后取出对应程序，在 SDK 9.3.0 模拟器中运行。三个包分别回放 96 秒，每秒截取四帧。使用合成 GPX，每 5 秒换一个位置，16 个区各选一个位置，另加香山和中轴。各点在停留约 4 秒时检查屏幕中心红点，对照桌面从瓦片还原的画面。排除文字、定位标志等后，三个版本的 18 个抽样位置均在中央有效区域匹配。每版 384 次状态栏读数均可识别。这些采样不能排除瞬时峰值。

三份原厂模拟 FIT 均通过 CRC 和两套解码器时序核对，能看到一次手动分圈、暂停和恢复。跨区跳点触发多次自动分圈，各有两个超过 5 秒的定位间隔，增强版和精简版最长 9 秒，标准版 10 秒。活动摘要终点与首圈终点重合，距最后定位约 2.74 公里。无有效心率或步频。不能将这种跳点数据当作真实跑步里程，也不能由此确认或否定字段对原厂记录的影响。

### 增强版连续移动

又用同一增强版程序，以每秒 3 米的合成输入向东穿过四张城区瓦片的公共角点。它是一条用于验证拼接的直线，不代表可通行路径。模拟器中执行一次手动分圈、暂停和恢复。启动 4 秒后的 368 个画面均显示红点，按道路图案反查的横向位置从 −34 走到 +35 像素，70 个位置依次出现，无倒退，末段可见青色轨迹。384 次内存读数均为 118.3 kB。截图频率为每秒四次，不能据此认定 GPS 或地图每秒更新四次。

|开始移动|经过交界|离开交界|
|---|---|---|
|![开始](measurements/beijing/crossing/cross-40.png)|![交界](measurements/beijing/crossing/cross-196.png)|![离开](measurements/beijing/crossing/cross-360.png)|

本次 FIT 的计时区间只有 18 个定位点，12 个间隔超过 5 秒，最长 6 秒。最后定位距离末圈终点约 12 米，距离活动摘要终点约 241 米。摘要再次采用了首圈终点。原厂记录能保存，仍不满足逐秒记录验收，原因尚待有无字段的真机对照。详见[逐帧结果和 FIT 摘要](measurements/beijing/crossing/trial.json)。

后续[分圈与纯计时字段对照](beijing-pair.md)附可供个人活动初筛的离线检查页。

## 数据来源

全市范围按 [Geofabrik 北京提取区](https://download.geofabrik.de/asia/china/beijing.html)选块。© [OpenStreetMap 贡献者](https://www.openstreetmap.org/copyright)，ODbL。高程取自 [AWS Terrain Tiles](https://registry.opendata.aws/terrain-tiles/) 的 Skadi 九个 HGT 文件。输入校验值见各版 report.json。使用 WGS84 和以北纬 40.25° 为基准的近似平面投影，比例尺随纬度略有变化。拿国内手机底图对照前应核对坐标系。

只绘制选定的 OSM 道路线和部分面，过滤标为禁入、私有的道路以及车道入口和停车场通道，未完整处理多边形关系。全市覆盖不保证每条胡同、每个园区和边界外都有数据，地图也不能表明通行权限。平坦地区可能看不到等高线。

## 本地重建

需安装 Connect IQ SDK、普通版 fr255 设备包、curl 和项目 Python 依赖。工作站要为大幅底图和编译器预留数 GB 内存。以下命令从仓库根目录运行。首次为自己的个人测试应用生成独立 UUID，后续更新沿用同一 ID 和私钥。私钥保存在仓库外。

```bash
python -m pip install -r requirements.txt osmium==4.4.0
export CIQ_KEY="$HOME/.garmin/developer_key.der"
export CIQ_BETA_ID="$(python -c 'import uuid; print(uuid.uuid4().hex)')"
python -m tools.beijing_build hd --download --export
python -m tools.beijing_build standard --reuse --export
python -m tools.beijing_build lite --export
```

首次增强版构建同时生成标准版资源。三份输出目录依次为 build/bj-hd、build/bj 和 build/bj-small，文件名均为 FR255-Pro-BJ-Beta.iq。重新导出已有资源时加 --reuse。下载会复用 build/beijing 和 build/cache 的缓存。若更换数据源，请使用干净的构建目录。上游 latest 数据会更新。

## 回放和复核

```bash
make test
make syntax
python -m tools.beijing_report build/beijing.html
python -m pip install libarchive-c==5.3 garmin-fit-sdk==21.225.0 fit-tool==0.10.0
bash tests/beijing_sim.sh build/bj-hd sites
python -m tools.beijing_trial build/bj-hd/run --review build/bj-hd/screens
bash tests/beijing_sim.sh build/bj-hd seam
python -m tools.beijing_trial build/bj-hd/seam --scenario seam --review build/bj-hd/crossing
```

前两条使用项目通用测试环境。HTML 使用仓库中的三版实测截图，支持离线切换位置。重跑模拟器还需要系统 libarchive 和 Docker，镜像版本取自 tests/simulator.sh。每次回放使用新目录，旧记录请先归档。状态栏出现新字形会标为未知，需人工检查 status.png。模拟轨迹仅用于测试，不可用于外出或上传成真实运动。
