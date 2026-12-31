# 北京全市图的等高线海拔标注

在普通版 FR255 原厂运动里自由看图，可用 **FR255-BJ-Labels-Beta.iq**，添加单字段整页 **FR255 Pro BJ**。进入活动后地图跟随定位，浅橙色数字旁的小短线指向对应的等高线，单位为米。数字表示该线的海拔。当前位置仍看红点，失去定位时看 NO GPS 提示。若要跟随指定 GPX、看爬坡规划或偏航提示，请选[路线导航版](beijing-west51.md)。

这是[20 米等高距版本](beijing-relief.md)的升级。每像素约 4 米，表盘宽约 1.04 公里，等高距 20 米，每 100 米加亮。未改变手表字段源码、地图覆盖或制图网格。标注预先写入图块，手表只加载当前视野涉及的位图。浅橙色数字的高度为 10 像素。可读性、资源加载速度和续航仍需普通版真机确认。

## 在手机上看

下载 HTML 文件，用能运行本地脚本的浏览器打开。初始画面是西山 900 米和 1,100 米等高线，WGS84 经度 116.0256578、纬度 40.06533395。点地图下方的数字即可框出对应标注。距离从预览中心算到线上的标注点，按地图网格估算，不代表爬升或路线里程。

- FR255-BJ-Labels-Quick.html 约 2.7 MiB，包含东城、香山、西山样点和两条内置轨迹附近图块。超出预览范围会提示无图。
- FR255-BJ-Labels-Map.html 包含全市 1,947 块和 19 个跳转点，可拖动、缩放并导入本机单段 GPX。网页显示附近最多四个完整数字。表盘范围模式按圆形视野筛选。关闭圆框后纳入更大视野，GPX 线或中心标记有可能遮住数字。
- 两份预览都在断网 Chromium 下测试 320、390 和 1024 像素三种宽度。网页中的操作不会改动手表安装包。样例来自真实路网，未经现场核验，请勿据此安排出行。

## 原有道路有没有被盖住

[标注清单摘要](measurements/beijing/labels/grid.json)和[逐像素对照](measurements/beijing/labels/check.json)使用与原图相同的九块 Skadi 高程、同一份 OSM 提取和边界。

1. 只考虑原图中可见的百米线，按锚点地理坐标做双线性插值，距最近整百米超过 6 米则舍弃。避开道路、步道、水系和所有等高线，检查整个数字矩形、两像素边距及三个像素的指引线。相邻锚点至少相距 96 像素。位置不足则跳过。
2. 从原 DEM 重画百米线，以实际高度编码取代显示颜色。11,115 处标注的锚点与对应高度全部相符。锚点插值的绝对差中位数 0.574 米、P95 为 1.976 米、最大 5.9 米。这里衡量同源制图差异，实地高程误差待独立核验。
3. 核对全部 1,148,387,328 个地图像素，1,263 块图中增加了 1,573,933 个浅橙色文字和短线像素。其余图块保持原样。原有 22,082,232 个各类道路像素、11,962,557 个水系像素及 54,461,020 个等高线像素全部在原位保留。新增标记只占用空白或公园底色。

## 西山长路线的局限

沿[西山 51.28 公里样本](beijing-west51.md)每 10 米取一点，并补入终点。以下为 [5,130 个位置的几何估算](measurements/beijing/labels/visibility.json)。有线不一定有空位放数字。没有完整标注时仍可看到图中已有的等高线。

|判断方法|有标注候选的位置|占比|最长连续无候选的抽样范围|
|---|---:|---:|---|
|本次全市自由看图，字框在圆内且避开中心定位点|1,685|32.8%|41.68 至 49.76 公里|
|已有西山全市导航版，按路线图层位置规则筛选|3,410|66.5%|24.16 至 25.73 公里|
|两套候选取并集，仅为后续设计估计|4,161|81.1%|28.58 至 29.79 公里|

导航版根据每条路线另选标注，包含普通等高线，表盘为路线和爬坡提示留出空间。两种统计使用不同的显示规则。上表未扣除实际字体限制、计时、比例尺、轨迹和标注间的遮挡。并集未作为组合版在模拟器实测，不计入 1.0 验收。

## 模拟器与数据口径

本次编译使用 SDK 9.3.1 的 fr255 设备包。回放使用 Connect IQ SDK 9.3.0 的 Linux 模拟器。普通数据字段从两份个人 Beta 中取出，模拟器内的程序和 GPX 按 SHA-256 核对。程序只读原厂活动位置与计时，不接管按键和活动保存。对照组是同设备类型的纯计时字段，也在运行 Connect IQ。真机原厂无字段对照仍空缺。

最初同时创建四个容器时，Docker 的 VFS 临时副本耗尽本地磁盘，未进入回放。改用内存盘共享只读的同版 SDK，四个隔离的 Linux 命名空间各自断网，使用独立的 HOME、临时文件和 Xvfb 显示。准备阶段一次未挂载 SDK 字体时，对照字段报 Invalid Font Specified。补齐原始字体后重新启动全部实例，本页只统计随后完成的回放。使用仓库中的同一套准备、按键和每秒四次截图脚本。下方 Docker 命令可分两批复测，留意本机镜像存储驱动所需空间。

- [18 处定位](measurements/beijing/labels/sites/trial.json)覆盖北京 16 个区、香山和中轴。每处停留五秒，在约第四秒比较画面与底图。跨区跳跃的 FIT 只用于核对保存流程。
- [西山三组对照](measurements/beijing/labels/report.json)取规划第 36.65 至 37.31 公里。按每秒 5 米产生 132 秒的模拟输入，附同源 DEM 海拔。另留五秒回放缓冲。输入第 62 秒视野开始包含相邻图块。第 13 秒手动分圈，第 26 秒暂停，第 35 秒恢复，末尾停止并保存。原始 FIT 由 Garmin FIT SDK 和 fit-tool 分别解码。
- 屏幕位置必须能通过底图内容独立匹配并有红点。百米线数字需全部前景像素与预期颜色相符。计划输入到首帧统计排除开始四秒、暂停附近第 25 至 36 秒、最后两秒和非唯一位置，缺帧排在末尾。未记录真实定位回调时刻，不用这个结果验收真机显示延迟。状态栏采样可能遗漏瞬时内存峰值。

18 个位置的抽样区域匹配率均为 100%，启动四秒后的 368 张截图均有红点。保存的 FIT 有 38 条计时内定位。模拟器状态栏 384 次采样均可读，最高 115.0 kB，与原底图同样本结果一致。[门头沟暂停页](measurements/beijing/labels/sites/bj-06.png)另显示字段绘制末尾曾采样到 119,032 字节，约 116.2 KiB。两者的采样时刻和显示口径不同，均不可作为真机完整峰值。表盘边缘可能只露出部分数字，请结合完整标注判读。

|西山同位置，回放约第 94 秒|原全市底图|海拔标注版|
|---|---|---|
|位置对应输入第 93 秒|![原底图](measurements/beijing/labels/plain-376.png)|![标注版](measurements/beijing/labels/map-376.png)|
|暂停画面|![原底图暂停](measurements/beijing/labels/plain-120.png)|![标注版暂停](measurements/beijing/labels/map-120.png)|

|SDK 9.3.0 断网回放|标注版|原底图|纯计时|
|---|---:|---:|---:|
|状态栏最高读数，528 次采样|115.0 kB|115.0 kB|5.3 kB|
|符合判读条件的位置|114/114|114/114|无地图|
|计划输入至匹配首帧 P95|896 毫秒|639 毫秒|无地图|
|计时内 FIT 定位|59|59|59|
|最长净计时间隔|4 秒|4 秒|4 秒|
|FIT 里程|700.42 米|700.42 米|706.05 米|
|末条定位至末圈位置|0 米|0 米|0 米|
|末条定位至活动摘要位置|526.86 米|526.86 米|531.85 米|

三组起播时刻相差最多 1 毫秒。两种地图都在启动四秒后取得 512 张有定位红点且能匹配位置的截图，均看到第 62 秒位置。[标注版](measurements/beijing/labels/map-frames.json)有 242 帧只有 1,100 米数字完整，193 帧同时看到 1,100 米和 900 米，77 帧只有 900 米。[原图组](measurements/beijing/labels/plain-frames.json)没有匹配到这两个数字。该路段专门选择了标注较多且会换块的位置，不能外推到整条路线。每帧的六项依次为编号、相对毫秒、对应输入秒、区域匹配率、是否有定位红点、完整数字列表。

三份 FIT 均通过文件校验和双解码。相对开始事件第 13 秒有手动分圈、第 27 秒暂停、第 35 秒恢复、第 132 秒停止。脚本在第 26 秒按暂停，实际记录的事件与计划相差约一秒。两种地图共享 58 个相同输入位置，按顺序逐条比较，仅 47 条的相对时刻和输入位置同时一致。三组的共同输入位置有 57 个。单次短测没有发现超过五秒的间隔，未验证完整保留所有采样，也无法根据这一轮的显示时差差值判断标注开销。

**已知异常**　全部活动摘要均对应第 12 秒输入，与首圈终点重合。未发现有效心率。模拟速度、海拔和里程不能代表户外表现。原厂记录完整性、Garmin Connect 同步、真机续航与稳定性均待验。若需查看原始证据，FR255-BJ-Labels-Review.zip 包含四份模拟 FIT、输入 GPX、截图采样、标注清单和报告。

## 重建与复测

在普通版 FR255 上安装时，按[无线安装步骤](wireless-install.md)使用绑定设备的同一个 Garmin 账号。这里导出的个人 Beta 最低固件版本为 25.02，沿用同一个应用 ID，会替换以前安装的同 ID 版本。下载时选 FR255-BJ-Labels-Beta.iq，文件为 83,616,186 字节，内部字段程序为 84,907,660 字节。对比[原图](beijing-relief.md)增加 739,868 字节。未向 Garmin 提交，尚未验证商店限制、蓝牙传输和真机安装。

按[合并版环境说明](beijing-combined.md#复现)安装编译工具和依赖。完整重建需要较大的电脑内存，导出本版时为 Java 堆设置了 14 GiB。先配置好自己的 CIQ_BETA_ID 和 CIQ_KEY，签名文件保存在仓库外。以下在干净的项目根目录执行。下载 FR255-BJ-Labels-Source.zip，解压后会提供 build/bj-relief、build/cache 下九块高程、build/west-input 下三个制图输入及 build/ring.gpx、build/xishan.gpx。无需联网获取地图。

```sh
python -m tools.beijing_build labels --export
python -m tools.beijing_label_review build/bj-relief build/bj-labels
python -m tools.label_visibility build/bj-labels build/west-input/west.gpx --source build/west-input
python -m tools.beijing_viewer build/bj-labels build/Map.html --samples build
python -m tools.beijing_viewer build/bj-labels build/Quick.html --samples build --compact
PYTHONPATH=. python tests/beijing_viewer_browser.py build/Quick.html build/bj-labels --compact
PYTHONPATH=. python tests/beijing_viewer_browser.py build/Map.html build/bj-labels
```

也可不解压资料包，用 `python -m tools.beijing_build labels --download --export` 从北京提取和高程开始重建。此路径需要地图下载和 OSM 处理环境。在线数据会更新，图块和标注数量可能不同。样例回放、路线分析和网页内置示例仍需上述固定样本。用 `--reuse --export` 重新导出已有目录。先移开旧测试目录和旧版 field.prg，防止混用程序。

按[测试环境](beijing.md#回放和复核)安装模拟器镜像、libarchive、官方 FIT SDK 和 fit-tool。断网回放原图与标注版时，脚本读取相应目录的 FR255-Pro-BJ-Beta.iq，另需纯计时对照程序。新旧两份 IQ 逐包构建。

```sh
python -m tools.beijing_build relief --reuse --export
bash tools/control-build.sh
bash tests/beijing_sim.sh build/bj-labels sites
python -m tools.beijing_trial build/bj-labels/run --review build/sites
bash tests/west_sim.sh build/bj-labels build/bj-relief build/west-input/west.gpx build/control.prg --labels
python -m tools.label_review build/bj-labels build/bj-relief build/west-input/west.gpx build/comparison
```

路网与道路数据 © [OpenStreetMap 贡献者](https://www.openstreetmap.org/copyright)，ODbL 1.0，[Geofabrik 北京提取](https://download.geofabrik.de/asia/china/beijing.html)。高程来自 [AWS Terrain Tiles Skadi](https://registry.opendata.aws/terrain-tiles/)。请勿将模拟器 FIT 上传到个人账号。
