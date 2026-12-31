# 20 米等高线与本机 GPX 预览

新增[全市海拔标注版](beijing-labels.md)，在本页的全市图上加了 11,115 处百米线高度。下表仍为原版记录。

[离线海拔与分圈复核](beijing-height.md)可核对 FIT 的累计爬升和逐点高度。西山模拟器记录存在高程异常，真机表现待测。

普通版 FR255 可以选北京全市图，或选择仅覆盖一条路线两侧的包。**20 米指相邻等高线的垂直高差。** 地图仍为约 4 米/像素，表盘横跨约 1.04 公里。原始高程分辨率、垂直误差和 GPS 精度没有随之提高。

## 按场景选包

在城区任意位置测试可选全市自由看图。如果要在北京看图并沿西山三峰路线导航，选择全市加西山。若 Garmin 不接受大包，西山单线版也保留 20 米等高线，只覆盖路线两侧各 250 米。市区专用的[环二环旧包](beijing-routes.md)仍可用。

|用途|个人 Beta 文件|IQ 字节|字段 PRG 字节|
|---|---|---:|---:|
|北京全市自由看图|FR255-BJ-20m-Beta.iq|82,876,318|84,164,972|
|北京全市 + 西山 16.39 公里|FR255-BJ-20m-Xishan-Beta.iq|82,902,533|84,293,372|
|仅西山 16.39 公里|FR255-BJ-Xishan-20m-Beta.iq|154,849|287,148|
|仅香港 51.71 公里|FR255-HK-51km-20m-Beta.iq|308,812|566,268|

原来 [13.03 MB 的标准版](beijing.md)把约 12 米范围画到一个像素，主要为控制包体和扩大视野。改为全市 4 米网格后，每块图的像素数增至九倍，IQ 为 57.03 MB。这个版本进一步加密地形线，全市 IQ 约 82.88 MB。设备存储容纳整份程序，字段每次只取当前视野需要的图块。SDK 单独限制位图数量和运行时内存。只看下载文件大小，无法判断安装是否能成功或显示是否流畅。

四份均为针对普通版 fr255 的个人测试数据字段，与原有测试包共享应用 ID 和签名公钥。只选一份，更新会替换旧版。SDK 清单标注最低固件 25.02。无线安装需按[个人 Beta 流程](wireless-install.md)自行在绑定手表的账号下提交并同步。未上传 Garmin，设备实际可用空间、商店限制及蓝牙安装待确认。全市版在原厂运动的整页数据字段里选 FR255 Pro BJ，含路线的版本选 FR255 Pro。使用和提示见[自由看图与进线导航](beijing-combined.md)。

## 先在浏览器走一遍路线

下载 FR255-BJ-20m-Map.html，在支持本地 HTML 的浏览器中打开。全部瓦片和两个公开 GPX 样本都在文件内，断网可用。默认定位在香山。点击西山三峰或环二环北段，用里程滑块沿青线检查岔路，起点和终点按钮可快速回看首尾。拖图时红点仍是视图中心，拖动里程条才会重新沿线定位。网页的缩放和平移只作用于预览。手表字段保持北向上、自动跟随。

也可点「打开本机 GPX」。文件只在浏览器本地读取，不上传、不修改安装包。使用 WGS84，限单段轨迹或单条路线，最多 50,000 点、12 MiB。若点在图外或存在多段，页面会拒绝预览。浏览器只检查轨迹点，打包器还会检查带缓冲的外接框。里程用与打包器相同的局部投影计算。导入私人 GPX 后，请勿分享含个人位置的截图。

已在断网 Chromium 中测试 320、390 和 1024 像素宽度，覆盖两个样本、本地轨迹、路线、重复点、滑动、清除及错误输入。18 个位置在 1024 像素宽度的指定表盘区域均与源瓦片匹配。手机文件预览器可能不支持大文件或脚本。

## 与全市 40 米版相比

|制图统计|40 米版|20 米版|
|---|---:|---:|
|北京位图资源|1,947|1,947|
|等高线可见像素|25,542,971|54,461,020|
|其中每百米加亮|未单独区分|10,241,165|
|道路和山径像素|22,082,232|22,082,232|
|水系像素|11,962,557|11,962,557|

[旧版数据](measurements/beijing/full/report.json)、[新版数据](measurements/beijing/relief/city/report.json)和[逐像素对照](measurements/beijing/relief/changes.json)使用同一批九块 Skadi 高程、同一份 Geofabrik 北京提取文件及边界。1,836 块发生变化。新增 25,397,628 个黑底上的等高线像素和 3,520,421 个原公园底色上的等高线像素。旧等高线位置全部保留。对比两版最终底图，水系、道路和山径各类像素在原位保持不变。统计未包括运行时的标题、线路和标注遮挡，也不能证明所有山径都已收录。

全市版普通等高线为棕色，100 米整数倍为浅橙色，公园在下层，水系与道路在上层。平地可能没有等高线。路线小包采用原来的棕色单色线，沿线选择空白处标注高度。若画面太密，可换回[40 米版](beijing-full.md)。

## 路线与独立高程复核

|路线|等高线段数 40 → 20 米|高程标注数 40 → 20 米|两侧各 250 米的检查点|识别爬坡|
|---|---:|---:|---:|---:|
|西山 16.39 公里|3,152 → 6,337|47 → 54|7,258|3|
|香港 51.71 公里|6,124 → 12,837|148 → 190|15,488|14|

[西山](measurements/beijing/relief/xishan/package.json)与[香港](measurements/beijing/relief/hk/package.json)路线小包保持原路线、道路和山径段数不变。单块最多分别有 153 和 179 段。20 米版的标注相对制图 DEM 的最大差异分别为 5.64 和 4.21 米，仅反映简化和取整等制图影响。

[香港独立地形复核](measurements/beijing/relief/terrain.json)使用[香港地政总署 5 米数码地形模型](hk-terrain.md)。从归档核对 GPX、缓存摘要、标注数量及制图误差，按打包设置重新计算锚点，经香港 1980 方格网投影后对独立网格做双线性插值。保留参考高程为零的点。没有从 PRG 反编译位置，也没有调整高程基准。

- 在 20 米版所有 190 处标注中，绝对差中位数 5.05 米，P95 为 18.31 米。40 米版的 148 个标注位置不同，中位数 4.47 米，P95 为 12.07 米。标注选址会随线条密度改变，不能据此推断同一点的精度变化。
- 由于边缘图块完整保留，部分标注在走廊外。按原始 GPX 的最近线段距离筛选，侧距不超过 250 米的 90 处标注，绝对差中位数 5.02 米，P95 为 15 米。下表列出全部差异超过 20 米的锚点。两处差异都已存在于原始高程数据之间。无法仅凭两份数据确定现场海拔。
- 51.71 公里包在起点、四分之一、二分之一和四分之三处的剩余爬升为 2,272、1,656、1,172 和 555 米，与地政总署参考的绝对差为 20.0、44.8、38.8 和 22.5 米，均在 A5 数值容差内。该指标与单个标注的高度误差分开判定。这个结果不代表北京的独立高程精度。

|经纬度 WGS84|距路线|标注|Skadi|地政总署|
|---|---:|---:|---:|---:|
|114.29461196, 22.42874575|148.7 米|60 米|59.98 米|82 米|
|114.33682089, 22.38767497|119.0 米|100 米|100.83 米|45 米|

## 断网模拟器结果

|东城|香山|平谷向东移动|
|---|---|---|
|![东城](measurements/beijing/relief/city/bj-00.png)|![香山](measurements/beijing/relief/city/bj-16.png)|![平谷](measurements/beijing/relief/city/crossing/pinggu.png)|

全市自由看图版做了两次 96 秒回放。[16 区加香山和中轴](measurements/beijing/relief/city/trial.json)的 18 个定点均看到了中心定位点，底图最低匹配率 100.00%。[中轴附近四块交界](measurements/beijing/relief/city/crossing/trial.json)的 200 帧中确认 200 帧，没有检测到反向跳动。平谷东向移动截图匹配率 100.00%，检查区内有 43 个青色轨迹像素。18 个离散抽样点不代表全市道路完整度。

|西山 40 米版|西山 20 米版|20 米版返回提示|
|---|---|---|
|![原版](measurements/beijing/combined/xishan/340.png)|![新版](measurements/beijing/relief/combined/340.png)|![返回](measurements/beijing/relief/combined/688.png)|

[全市加西山与纯计时对照](measurements/beijing/relief/combined/report.json)同时回放 200 秒，起播相差 10 毫秒。地图字段在进线前的两个抽样窗口共 120/120 帧显示 BJ MAP。第 28.324 秒首次观察到暂停，第 140.070 秒出现偏航，第 170.065 秒显示返回。前四秒后 784 帧都出现定位点与路线，751 帧匹配底图。[逐帧数据](measurements/beijing/relief/combined/frames.json)保留所有未匹配帧。其中 31 帧处于[暂停](measurements/beijing/relief/combined/120.png)状态，与最佳候选的差异限于内存文字区域，横坐标 77 至 181，纵坐标 146 至 155。另两帧在偏航提示出现时连表框一起向左偏移 5 像素。[第 560 帧](measurements/beijing/relief/combined/560.png)和[第 561 帧](measurements/beijing/relief/combined/561.png)在横坐标 10 至 249 的全高度范围与[第 562 帧](measurements/beijing/relief/combined/562.png)横坐标 15 至 254 的像素完全一致。

按[原方法](beijing-combined.md#两组-200-秒模拟结果)排除重复位置、启动、暂停等时段。20 米版确认 77/77 个唯一网格位置，输入至首次画面匹配的 P95 为 1,085 毫秒。40 米版为 77/77、1,139 毫秒，内存最高采样 142.3 kB。FR255-BJ-20m-Compare.html 并排显示两版共同确认的 77 个位置，拖动滑块可查看每个位置首次匹配时的画面。两次回放独立运行，不据此断定两版有速度差异。

### 原厂活动记录

|测试|采样帧数|SDK 最高采样 kB|计时内定位数|超过 5 秒的间隔|最长间隔（秒）|末圈与摘要终点距离（米）|
|---|---:|---:|---:|---:|---:|---:|
|全市 18 点|384|115.0|37|2|10|2742.61|
|全市跨块|384|115.0|24|8|8|66450.62|
|全市加西山|800|142.9|61|9|12|294.77|
|纯计时对照|800|5.3|62|9|12|300.07|
|[西山小包](measurements/beijing/relief/xishan/report.json)|560|57.6|45|9|9|136.8|
|[香港长线包](measurements/beijing/relief/hk/report.json)|560|116.1|29|13|13|183.4|

每个小包只模拟其中一段 140 秒，均观察到偏航和返回。内存取自 SDK 状态栏，每秒采样四次，无法排除两次采样之间的峰值。六份模拟活动均通过 CRC 和双解码，均读到一次暂停、一次恢复和一次手动分圈。全市两次人为跨区跳转还分别触发了 15 次和 5 次距离分圈，共 17 圈和 7 圈。其余各为两圈。各份 FIT 的活动摘要终点坐标都停在首圈终点。跨区测试人为跳转位置，故终点差距很大。计时对照也有记录间隔和摘要异常。仅凭这些测试无法判定真机是否丢点，也无法把异常归因于地图字段。保留原始 FIT，未重写活动摘要。

### 测试条件与未通过项

- 编译采用 SDK 9.3.1，断网模拟采用 SDK 9.3.0。普通字段逐包核对 IQ 内的 PRG 与实测文件，单独核对应用标识、开发公钥、目标设备及签名字段。手表上的 GPS 输入、心率、电量、分圈、暂停与恢复、保存和同步均需真机复核。纯计时数据字段仍运行在 Connect IQ 环境中，未安装任何字段的原厂活动对照待做。
- [五份未计入结果的记录](measurements/beijing/relief/excluded.json)都通过了 FIT CRC。西山小包两次分别出现停止动作晚 726 毫秒、第 336 帧晚 2,285 毫秒。另一次小包、合并版与纯计时对照并行，最大采样偏差分别达 7,307、7,646、7,095 毫秒。三者同时受影响，原因待查。重测时将大包编译与回放错开，每帧压缩后暂存内存，在保存活动的操作结束后统一写入截图。仍按原有动作 500 毫秒、采样 1,000 毫秒的容差检查。FR255-BJ-20m-Evidence.zip 保留这些尝试的 FIT 和动作时间。
- [香港 20 米导航逻辑测试](measurements/beijing/relief/navigation.txt)另用香港缓存按下方命令制图。裁剪范围与路线包生成器有差异，共 20,657 段，发布路线包为 20,651 段。字段 25 项和独立应用 20 项通过，各完成 5,151 帧回放。另各输入 36,001 个模拟时间点，横纵坐标各加入最多 6 米扰动，未观察到误报。测试框架使用 8 MiB 堆，十小时指逻辑时钟跨度，无法据此判断十小时实际续航、内存或原厂记录是否完整。

```bash
make map GPX=build/hk/route.gpx DEM=build/hk/map.npz OSM=build/hk/highways.osm SCALE=4 INTERVAL=20 TOLERANCE=1 CORRIDOR=250
bash tests/simulator.sh --hk-navigation
```

## 复现

按[合并版环境说明](beijing-combined.md#复现)配置 SDK、签名、Python 依赖和模拟器。全市重建需要较多内存，建议逐包编译。解压 FR255-BJ-20m-Source.zip 到新检出的项目根目录可跳过下面前三条命令。压缩包包含全市图块、原始北京路网、边界及两个公开 GPX 样本。首次生成路线还需要下载所需高程。

```bash
python -m tools.beijing_build relief --download
python -m tools.beijing_route xishan build/xishan.gpx
python -m tools.beijing_route ring build/ring.gpx
python -m tools.beijing_viewer build/bj-relief build/Beijing.html --samples build
PYTHONPATH=. python tests/beijing_viewer_browser.py build/Beijing.html build/bj-relief
python -m tools.beijing_build relief --reuse --export
python prepare.py build/xishan.gpx --basemap build/bj-relief --beta --output build/xishan-city
python prepare.py build/xishan.gpx --beijing --interval 20 --beta --output build/xishan-only
```

在地图管理工具中勾选「要求 20 米等高距」可以对自己的 GPX 使用更密的等高线。单路线模式默认 40 米。北京合并模式自动采用所选底图的等高距，明确要求 20 米却选择旧底图时会拒绝生成。保留已有的单块线段上限和容量检查。

40 米全市底图可按[原版命令](beijing-full.md#复现制图与回放)重建。下面是全市数据检查和模拟器复核。两次整图模拟需使用全新的输出目录。香港部分先按[香港地形复核](hk-terrain.md)准备 landsd.zip、pyproj 和原始 GPX。香港两版需使用同一份 OSM 与高程缓存。归档里的程序、清单和实际回放文件应保持一致。

```bash
python -m tools.beijing_relief build/bj-full build/bj-relief
bash tests/beijing_sim.sh build/bj-relief sites
python -m tools.beijing_trial build/bj-relief/run --review build/sites
bash tests/beijing_sim.sh build/bj-relief full
python -m tools.beijing_trial build/bj-relief/full --scenario full --review build/seam

python prepare.py build/hk/route.gpx --beta --interval 40 --output build/hk40
python prepare.py build/hk/route.gpx --beta --interval 20 --output build/hk20
python -m tools.hk_contours build/hk40/FR*/FR255-Pro.zip build/hk20/FR*/FR255-Pro.zip build/hk/route.gpx build/terrain.json
```

路线小包的[140 秒测试](beijing-routes.md)沿用西山目标 2,800 米和香港目标 6,700 米。全市加西山的[200 秒对照](beijing-combined.md#断网模拟器对照)改用 build/bj-relief。使用本轮经过复核的原始截图时，可运行下列命令。对比器需要匹配仓库内两次回放的 FIT 和画面摘要，独立重新运行的截图有时间差，需另行审核。

```bash
python -m tools.contour_player 旧版西山构建目录 新版西山构建目录 对比.html
python tests/contour_browser.py 对比.html
```

道路和步行关系 © [OpenStreetMap 贡献者](https://www.openstreetmap.org/copyright)，ODbL 1.0。[Geofabrik 北京提取文件](https://download.geofabrik.de/asia/china/beijing.html)。高程来自 [AWS Terrain Tiles Skadi](https://registry.opendata.aws/terrain-tiles/)。香港 GPX 和独立 DTM 的来源及限制见[数据与方法](hk-terrain.md#数据与方法)。样本路线未经现场通行核验，合成偏航轨迹禁止用于出行。
