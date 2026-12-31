# FR255 Pro

[1.0 目标与验收标准](docs/acceptance.md) · 普通版 FR255 离线完成 50 km 山地路线、连续运行 10 小时，并保留原厂运动记录。[v0.3 走廊地图验证](docs/v03.md) · 真机对照待验。

面向普通版 Garmin Forerunner 255 的离线地形图实验。只使用 Connect IQ 应用接口，不修改固件、引导程序和升级流程。**两个入口均已针对 fr255 编译。内置演示使用虚构地形，下方香港回放使用真实 GPX、DEM 和 OSM 数据。尚未通过真机验证，不可依赖本原型导航。**

## 北京城区测试选哪一版

推荐[全市详图 FR255-BJ-20m-Beta.iq](docs/beijing-relief.md)。不用 GPX，在原厂运动里添加整页数据字段 **FR255 Pro BJ**。没有数据线可参考[个人 Beta 无线安装](docs/wireless-install.md)。安装包单独提供，仓库保留源码、构建说明和实测截图。大包能否通过 Garmin 上传、同步并装进普通版手表仍待确认。

|东城同一位置，普通版 FR255 模拟器|[标准版 13.03 MB](docs/beijing.md)|[详图版 82.88 MB](docs/beijing-relief.md)|
|---|---|---|
|原尺寸画面|![东城标准版](docs/measurements/beijing/standard/bj-00.png)|![东城详图版](docs/measurements/beijing/relief/city/bj-00.png)|
|每像素距离 / 表盘横跨|约 12 米 / 3.12 公里|约 4 米 / 1.04 公里|
|等高距|40 米|20 米|
|18 点模拟器最高内存读数|114.8 kB|115.0 kB|

标准版能看到更远，但相邻步道容易画到同一像素。详图版把同一区域的像素数提高到九倍。两版都按视野读取图块，表中是短时采样，不能代表真机峰值。[路网细节和 18 处截图对照](docs/beijing-west51.md#为什么换掉-13-mb-底图) · [全市图加西山 51 公里路线](docs/beijing-west51.md)

## 最近验证

**[手机离线核对 FIT 起终点](docs/beijing-markers.md)** · 可选一份独立实测 GPX，分开核对首末定位、末圈和活动摘要。西山两轮模拟活动的四份摘要均与首圈终点重合。

**[西山定位与原厂记录复测](docs/beijing-timing.md)** · 全市版截图覆盖了全部 194 个测试位置。诊断版在定位回调中缺少 9 个点，其中 3 个仍出现在同一台模拟器的 FIT 里。附逐秒对照与复测方法。

**[北京西山 51 公里测试包](docs/beijing-west51.md)** · 北京全市 4 米底图、20 米等高线和 23 段爬坡。可用离线网页跳到第 50 公里，或在模拟器里对照原厂 FIT。线路按真实 OSM 道路规划，未实地核实，请勿据此出行。

**[西山 FIT 海拔与终点复核](docs/beijing-height.md)** · [离线检查页](tools/fit_mobile.html)支持核对逐点海拔、分圈与累计爬升。SDK 9.3.0 模拟器在已知高度试验中将 500 米输入差记录为 100 米。勿用模拟 FIT 代替独立地形和真机爬升验收。

**[20 米等高线与本机 GPX 预览](docs/beijing-relief.md)** · 北京全市底图恢复公园内的地形线，每 100 米加亮。可用浏览器打开本机 GPX 沿线看图。另有西山和香港的 20 米路线包。真机安装、原厂活动与续航待验证。

**[北京全市四米底图 + GPX 导航](docs/beijing-combined.md)** · 同一个数据字段可以在全北京看图，首次匹配预装路线后显示沿线进度、爬坡和偏航提示。城区测试选环二环北段，山区样本选西山。真机安装、记录和续航待测。

**[北京全市四米版](docs/beijing-full.md)** · FR255 Pro BJ 数据字段，城区及郊区统一约 4 米/像素，等高距 40 米。无需导入路线。可查看[18 个位置的模拟器截图](docs/measurements/beijing/full)和[无线安装说明](docs/wireless-install.md)。57.03 MB 安装包的商店接受情况和真机安装仍待确认。也可选[城区增强版及更小的包](docs/beijing.md)。下方 GPX 路线功能使用单独的构建入口。

**[北京 GPX 导航测试](docs/beijing-routes.md)** · 可选环二环绿道北段 8.41 公里或西山三峰连续段 16.39 公里。也能从自己的 GPX 导出个人 Beta。三组断网模拟回放均出现偏航和返回提示，FIT 摘要终点仍有异常。

[北京六方向里程复核](docs/beijing-axes.md) · 模拟器回放的东西向里程比球面距离多约 30.5%。[离线 FIT 检查页](tools/fit_mobile.html)可按相同记录区间比较累计里程与定位连线，显示覆盖秒数和排除原因。

[全市四米版连续分圈对照](docs/beijing-mile.md) · 四次模拟活动都在首圈之后继续记录定位，活动摘要终点仍停在首圈。[离线 FIT 检查页](tools/fit_mobile.html)可核对后续定位数和最长间隔的位置。

[北京地图故障保护](docs/beijing-protection.md) · 城区详图缺块时退回全市底图。底图无法加载时仍显示原厂计时。附[无线安装步骤](docs/wireless-install.md)和[新版模拟器实测](docs/measurements/beijing/protected-release)。

[北京增强版与纯计时字段对照](docs/beijing-pair.md) · 下载[离线 FIT 检查页](tools/fit_mobile.html)，用浏览器打开即可复核一份或两份单项活动的定位间隔、心率、分圈及摘要终点。个人 FIT 不离开设备。

[没有数据线时安装测试版](docs/wireless-install.md) · 个人 Beta 需要使用绑定手表的同一 Garmin 账号提交 `.iq`，然后通过手机同步。普通下载包中的 `.prg` 需要数据线。

[偏航后定位跳到终点附近](docs/far-branch.md) · 即使上次确认位置已过去一分钟、直线移动超过 80 米，字段也会继续核对异常的里程跳变。黄色 `ROUTE ?` 表示仍处于偏航状态，请核对路标和实际位置。

[用同步实测 GPX 复核原厂 FIT](docs/reference.md) · 可选核对定位间隔和连续重复坐标。合成十小时样本中，一次间隔两端重合，参考轨迹却走出了 41.62 米再折返。

[18 处跨块位置复测](docs/tempo.md) · 两台断网模拟器交换每点 1 秒和 3 秒的回放顺序。四轮均确认了全部目标和 36 次进出切换，原长路线上的画面缺口未复现。

[香港路线跨块实测](docs/crossing.md) · 断网模拟器的原厂 FIT 包含全部 237 个抽样位置。984 张表盘截图确认 219 个位置和 200 次相邻切换，另有 18 个位置只见于 FIT。

[摘要终点与较早分圈](docs/endpoint.md) · 同一香港往返路线，四份模拟器 FIT 的摘要终点都与首圈终点重合。两份偏差只有 23.87 米。户外复核现会列出该圈之后的计时、定位和里程，单独核查可加 `--check-summary`。

[地图跟随与原厂记录对照](docs/transition.md) · 四台模拟器回放同一段 92 米位移。停留后跳变时，两种字段都出现相同的 18 秒定位间隔。匀速时两份 FIT 都能唯一匹配到相同的 5 个输入位置，时间戳相差 1 秒。

[偏航后的返回确认](docs/return-guard.md) · 香港环线上，定位可能跳到几十米外的另一段路线。新版会在检测到不可信的里程跳变时中断返回计时。黄色 `ROUTE ?` 表示仍在偏航，需核对位置。四处模拟器回归均通过。

[规划路线里程跳变复核](docs/branches.md) · 用原厂 FIT 和规划 GPX 检查相邻位置是否落在不同路段。香港两份六秒漂移样本都在返回时出现约 51 公里的里程跳变。已接入户外批量检查。

[FIT 定位与分圈复核](docs/positions.md) · 本地复核页能标出短时间大位移和两圈衔接时的坐标偏差。22 份模拟器 FIT 中，20 份多圈活动的摘要终点都落在首圈终点。请同时核对逐点位置、末圈和现场标记。

[环线持续漂移对照](docs/drift.md) · 香港路线出发 375 米处，定位偏移约 34 米就可能跳到 51 公里外的终点路段。新版在无法确认进度时显示 `ROUTE ?`。模拟器四处连续漂移五分钟，定位恢复后均在首点恢复进度。原厂 FIT 仍可能保存错误坐标。

[地图页可见时长](docs/observer.md#记录地图可见时长) · [离线现场记录页](docs/observer.html)可选记录手表翻页，用 FIT 和操作表分别扣除暂停。长测要求净计时内至少 80% 可见地图。未确认时间单列，真机续航待验。

[四种 FIT 写入方式对照](docs/write.md) · 仅权限、仅注册、只写摘要三组的最长位置记录间隔均为 21 秒，逐条写入组为 1 秒。户外复核可查看记录、分圈、摘要中附加字段的分布。普通包保持不变。

[定位回调与 FIT 记录密度](docs/counter.md) · 三个模拟器地图字段都收到 155 次计时中的有效定位回调，保存的位置记录却分别为 26、157 和 156 条。实验用计数器可能影响写入频率，普通安装包保持原样。

[偏航短振动与原厂计时](docs/pulse.md) · 数据字段在开始计时前显示 READY。运动中确认新偏航后，根据设备设置尝试短振动一次。模拟器能检查调用，实际手腕提醒待真机验证。

[折返记录核查](docs/turn.md) · 用 `python -m tools.course_check route.gpx activity.fit --bends` 在弯道和折返点增加抽查，检查原厂 FIT 是否按顺序记录了先后经过同一地点的路段。

[环线终点旗与逐段核查](docs/arrival.md) · 最后一公里显示米数。沿线剩余与直线距离都足够近时提示 NEAR END，仍由使用者在原厂运动中停止和保存。新增 `python -m tools.course_check route.gpx activity.fit`，按路线顺序核对原厂定位记录。

[八次暂停后的逐圈计时对照](docs/lap-clock.md) · 断网模拟器中，两组各 26 项操作均能配对。地图字段净计时比按键记录多 8.431 秒，纯计时字段多 7.554 秒。两组都超出容差。[现场复核工具](docs/observer.md)可生成逐圈离线报告。

[在暂停页查看内存](docs/ram.md) · 普通地图字段在计算和绘制后采样。暂停时若能看到整页地图，RAM 为最高已用字节数，N 为采样次数。恢复运动后读数隐藏。可将[抄录表](docs/ram-template.csv)与本地 FIT 配对复核。

[核对原厂 FIT 的最后一段轨迹](docs/tail.md) · 同一路段持续输入位置时，地图字段和纯计时字段的最长定位间隔均为 5 秒。提前结束输入时分别为 17 和 9 秒。终点复核页增加暂停和失锁分段，并单独提示最后两次定位之间的长间隔。

[在青线上辨认 GPX 前进方向](docs/ahead.md) · 跟随定位时，亮黄色箭头标出前方路线走向。图上方为北。偏航、暂停、定位过期、路线不确定或平移时隐藏。原厂记录请用整页数据字段。

|原厂活动地图字段|独立应用 4×|暂停后|
|---|---|---|
|![弯道](docs/measurements/ahead/field-21.png)|![放大](docs/measurements/ahead/app-30.png)|![暂停](docs/measurements/ahead/field-31.png)|

[复核逐秒重复的位置](docs/repeat.md) · 模拟器回放两份相差 60 米的合成 FIT，四次保存里程均为 88.18 米。户外报告现可找出逐秒坐标不变但里程仍在增加的区段。

[速度与原厂 FIT 记录间隔](docs/speed.md) · 四次模拟器直线回放中，慢速与快速的位置记录间隔中位数分别为 14 和 5 秒，对应 21 和 22.5 米。两次地图回放的状态栏最高读数均为 116.8 kB。

[停留前后原厂 FIT 对照](docs/dwell.md) · 两种字段在相同位置都出现过 14 秒的记录间隔，两端相距 2 米。户外复核工具新增直线距离和里程增量，所有长间隔仍保留。

[原地停留时的定位提示](docs/stationary.md) · 相同坐标可以是有效更新。超过 5 秒没有新回调时，独立应用会隐藏红点并显示 GPS STALE。原厂活动字段在本轮模拟器停留期间持续显示位置。

[离线地图岔路修复](docs/junctions.md) · 自动打包会检查路口附近是否缺少线段。香港样本三处山径在模拟器 4× 画面中已恢复连通。旧地图需重新生成。

[停止前的定位空档与自动复测](docs/stop.md) · 四个断网模拟器对照普通地图字段和纯计时字段，自动保存 FIT、按键时刻、画面和内存读数。延长计时后仍可复现 10 至 11 秒的空档。

[近邻路段漂移对照](docs/branch.md) · 香港路线出发 375 米处曾因 34 米定位漂移误报已完成 99%。新版先显示 `ROUTE ?`，定位恢复后再更新里程和爬坡。模拟器 FIT 仍记录漂移点。

[香港路线剩余爬升复核](docs/hk-terrain.md) · 六条公开路线的 24 个检查点均在容差内。可用原始 GPX 与安装包在本地生成离线对照页。真机显示与实测高程仍待核对。

[独立看图与一键回中](docs/pan.md) · START 切换缩放、东西、南北，UP/DOWN 调整。平移后底图固定，按 BACK 保持倍率并恢复跟随。**要保留原厂记录，请用 field.prg。**

[技术研究](docs/research.md) · [路线图](ROADMAP.md) · [验证记录](PROGRESS.md)

[暂停与恢复对照](docs/resume.md) · 四份模拟器 FIT 中都出现过 6 秒定位间隔。用[离线分段页](docs/outdoor.md#分开查看每个计时段)查看每段首尾记录。

[原厂 FIT 终点核对](docs/laps.md) · 对照末条定位、每圈终点和活动摘要，支持用实测 GPX 检查 30 米偏差。

[离线现场记录页](docs/observer.html) · [使用与复核](docs/observer.md) · 观察员可独立记录分圈、暂停、恢复、停止和保存，再与同名 FIT 逐项核对。请先下载 HTML 到本地。

[暂停时跳点与自动分圈对照](docs/step.md) · 模拟器未触发自动圈也会出现连续停止事件。[只读诊断命令](docs/fit-timing.md#计时事件无法配对时)可以保留无法配对的原始计时序列，严格复核仍会报错。

[普通地图字段逐帧验证](docs/screen.md) · 香港路线快速回放，144 个输入点中识别出 143 个位置。127 个位置可与播放器配对，画面时间差 P95 为 501 毫秒。暂停与 FIT 记录仍有差异，真机待验。

[按路段核对定位间隔](docs/gap-compare.md) · 离线复核页按地点比较不同配速的短测，优先列出地图组有长间隔、两趟原厂基线都连续的位置。已用四份合成 FIT 验证。

[原厂计时与终点对照](docs/clock.md) · 8 份模拟器 FIT 全部保存。手动分圈的 6 份活动摘要终点均落在第一圈终点。[核对累计暂停及净计时](docs/fit-timing.md)

[暂停活动时的地图和偏航提示](docs/hold.md) · 暂停时红点继续跟随定位，恢复后重新计时确认偏航和返回。两版模拟器 FIT 均保存成功，净计时与终点仍有差异。

[慢速越野、暂停与分圈](docs/boundary.md) · 同步回放香港路线，两组均记录四次手动分圈和两次暂停、恢复。净计时和定位长间隔仍待核查。[逐次检查 FIT 样本](docs/outdoor.md#核对每次暂停恢复和分圈)

[折返位置与原厂 FIT 对照](docs/offsets.md) · 两组模拟器按实际收到的位置核对 76 条方向提示。原轨迹组有 4 个输入点保存在 FIT 中，但没有对应的字段回调候选。

[重合路段恢复进度](docs/rejoin.md) · 香港路线两轮模拟器回放均恢复去程里程。第一轮 FIT 唯一匹配率、复测按回调序号核对方向未通过。

[偏航后最远 250 米的返回方向](docs/return-guidance.md) · 100 个位置的跨块测试和普通预算回放。方向指向 GPX 最近点，请沿安全道路返回。

[FIT 终点和保存时机](docs/finish.md) · [八份 FIT 的位置间隔对照](docs/coexist.md) · [真机记录和失锁时段复核](docs/outdoor.md#用现场观察复核长间隔) · 单独报告启动和停止边界，保留无法配对的间隔。

[离开地图、定位恢复与故障后的 FIT](docs/edge.md) · 灰色斜线表示未打包区域。图外隐藏红点，读图失败时字段显示原厂计时。

[回放里程偏差对照](docs/distance-trial.md) · 在三种纬度检查东西与南北方向的 FIT 距离，说明模拟器里程的适用范围。

[等速回放与 FIT 逐秒复核](docs/recording-trial.md) · 检查直线与转弯路段的记录密度，区分缺记录、缺位置和缺心率。

[原厂暂停与跳点对照](docs/pause-trials.md) · 对照普通地图字段与纯计时字段的 FIT 计时和距离分圈。

[定位失锁与恢复测试](docs/gps-recovery.md) · 丢失定位时保留最后可用的地图区域，隐藏当前位置。明确无可用位置时显示 NO GPS，回调超时显示 GPS STALE。

[四条山地路线爬升复测](docs/hill-trials.md) · 生成地图时会比较 GPX 自带高程与 DEM 的剩余爬升，提示分歧明显的位置。

## 导入自己的路线

[中文地图管理工具与安装说明](docs/v07.md) · [核对原始 GPX 和复制后的 PRG](docs/v07.md#核对原始路线和复制结果) · 已配置依赖时运行 `python map_manager.py`，选择 GPX，默认生成保留原厂活动记录的 Data Field。无桌面时可运行 `python prepare.py my-route.gpx --build --target field`。生成的 ZIP 可用 `python bundle.py /path/to/FR255-Pro.zip` 校验。仍需真机确认兼容性和容量。

[密集 GPX 导入验证](docs/v07.md#密集轨迹与导航页) · 自动压缩过密的导航页，按原始里程核对每个输入点。已用香港路线插值生成 36,001 点的测试文件。

[密集路段模拟器对照](docs/dense-probe.md) · 在普通内存预算下复测导航换页，对比诊断字段、安装包里的地图字段和纯计时字段保存的 FIT。

## 样本和实测记录

[普通版 FR255 记录设备核对](docs/outdoor.md#先检查记录设备) · 只有活动 FIT 也可先查型号、固件、同表记录及活动时段重叠。

[原厂计时和分圈复核](docs/fit-timing.md) · [合成心率和步频回放](docs/heart.md) · 使用含已知传感器数值的 FIT，对照普通字段、故障字段和纯计时字段。户外复核工具会检查心率缺测、计时间隙、圈次和分圈总计。

[地图异常与原厂计时](docs/fallback.md) · [四组 FIT 逐段复核](docs/fallback.md#逐段复核定位间隙) · 可捕获异常发生后，字段显示 MAP OFF 和原厂活动计时。该次活动中地图停用，请使用备用导航。模拟器故障程序仅用于开发测试。

[v0.9 真机测试准备与模拟器回放](docs/v09.md) · 香港样本带 148 处高程标注。查看[原厂活动对照流程](docs/outdoor.md)，可在本地核对 FIT、起终点和耗电表。尚无真机成绩。

[第三阶段实测报告与模拟器截图](docs/phase3.md) · 使用 `make real` 获取真实样本，`make real-build` 构建，`make real-sim` 运行两组模拟器测试。默认 make map 仍使用合成地图。

10 km 样本可执行 `make long` 生成地图，`make long-build` 构建，`make long-sim` 连续回放三遍。更换地图后，之前生成的程序需重新编译。使用自己的路线时可给 make map 等命令追加 `CORRIDOR=250`，单位为路线单侧米数。需准备覆盖整个走廊的 DEM 和 OSM XML。

[v0.4 香港 51.71 km 覆盖与模拟器证据](docs/v04.md) · 使用 `make hk` 检查覆盖，`make hk-build` 编译，`make hk-sim` 运行回放。使用自己的单段 GPX 可执行 `python prepare.py my-route.gpx --build`。首次联网下载会向地图服务发送路线外接框和高程瓦片编号。缓存齐全后可加 `--offline`。

[香港路线十处偏航与折返回归](docs/nav-trials.md) · 运行 `make hk-nav`，在模拟器中检查十处偏航、失锁与 36,001 次加速导航更新。真机十小时测试待完成。

[v0.5 路线进度、偏航与返回测试](docs/v05.md) · 两个入口支持显示完成比例和剩余距离。运行 `make hk-build` 后用 `python tools/hk_offset.py` 生成模拟偏航轨迹。字段使用原厂按键，建议整页显示。

[v0.6 爬坡规划与三条路线高程对照](docs/v06.md) · 地图生成时同步生成爬坡计划和海拔剖面。可查看 build/climbs.json，或在自动打包报告中检查 elevation。低起伏路线的估值可能偏差很大，手表对此类路线显示 LOW RELIEF。参见[低起伏路线修正](docs/relief.md)及[密集短坡对照与模拟器复测](docs/short-slopes.md)。

[v0.8 性能与内存采样](docs/v08.md) · 用普通字段内存预算复测换块和失锁恢复。包含匿名诊断数据、复测命令和空白耗电记录表。尚无真机耗电数据。

![合成地形的桌面预览](docs/demo.png)

棕色为等高线，白色为道路，绿色为山径，青色为 GPX。上北下南。示例数据完全虚构。图片来自 Python 渲染，不代表手表画面或性能。

## 快速运行

在仓库根目录使用 Python 3.12、GNU Make。可先用 python -m venv .venv 创建并激活虚拟环境。

```sh
python -m pip install -r requirements.txt
make test
```

查看 build/preview.png 和 build/generated/Offline.mc。仅生成地图执行 make map。预览模拟圆屏裁切，不含动态位置和文字。

## 更换路线

使用同一区域的 WGS84 GPX、OSM XML 小型摘录和高程数据。下例坐标仅说明单瓦片裁剪，需配套自己的路线与道路。

```sh
python hgt.py N30E120.hgt 120.09 30.09 120.11 30.11 local.npz
make map GPX=local.gpx OSM=local.osm DEM=local.npz INTERVAL=20 SCALE=8
```

- GPX 接受 trkseg 和 rte。OSM 解析 highway，path、footway、steps、bridleway 归入步道，缺失节点处分段。未处理通行权和桥隧，不能据此判定可通行。发布真实数据时遵守 [OSM 署名与 ODbL](https://www.openstreetmap.org/copyright) 及 DEM 来源条款。私有轨迹保存在仓库外，编译后的程序也包含路线。
- 高程输入支持单个 1201 或 3601 边长的大端 SRTM HGT。也可直接提供 NPZ，z 为自北向南、从西到东的米制二维数组，缺测填 NaN，bounds 为西南和东北角采样点的经纬度。等高距单位米，默认 20。不跨日期变更线，不支持极区。
- 局部等距近似以轨迹包围盒中心为原点，默认 8 米/像素，默认方形边长约 2.048 km。走廊模式可覆盖更长路线。道路和等高线裁到地图内，数据缺失区域不会补全。符合避让条件的等高线在手表上标注整数米值。桌面预览只显示线条。
- Douglas-Peucker 简化阈值默认 0.65 像素，可用 TOLERANCE 调整。固定图 4×4 块，走廊图按路线展开，每块 64 像素，边界允许坐标 64。每个 Number 从高到低为 2 位图层及四个 7 位坐标 x1、y1、x2、y2。固定图最多 800 段，走廊图最多 2000 块，单块最多 400 段，仅为编译前保护阈值。默认倍率使用预绘图块，放大时切换矢量，两种模式均只缓存可见块。放大不增加细节。

可选检查：安装 Node.js 和 npm 后运行 `make syntax`。此命令在 build 下安装固定版本的第三方 Monkey C 解析器并检查两个入口、共享绘图代码和生成地图的语法。仍需 Garmin SDK 验证 API 和编译结果。

## 云端构建和模拟器测试

在 /workspace/255pro 执行以下命令。需要 Java、OpenSSL、Docker 和上面的 Python 依赖。首次使用需下载数 GB 数据。云端使用的 Docker vfs 存储驱动建议预留 25 GB 空间。

```sh
bash tools/cloud-sdk.sh
bash tools/cloud-build.sh
make sim
```

第一条安装官方 Linux SDK 9.3.1 并从固定摘要的 [社区测试镜像](https://github.com/matco/connectiq-tester) 提取 fr255 设备资料。下载校验值来自本次官方 HTTPS 下载。第二条生成 build/field.prg 和 build/app.prg。未设置 CIQ_KEY 时每次使用新临时密钥，不能用于持续签名升级。需要稳定签名时指定自己的 DER 密钥。

make sim 通过同一镜像中的 9.3.0 工具链独立编译带测试的程序，分别在 fr255 模拟器中运行。容器断网，不挂载私钥。测试检查第一段全部点的逐帧投影、内存采样、失锁清除，以及 260×260 离屏画布在无定位、居中、放大平移和图外状态下能否完成绘制。没有做像素比对、物理按键或 GPS 信号测试。

## 本机 SDK 与交互检查

1. 按 [Garmin 入门文档](https://developer.garmin.com/connect-iq/connect-iq-basics/getting-started/) 安装 SDK Manager、Connect IQ SDK 和 fr255 设备包。将 SDK 的 bin 加入 PATH，检查 java -version、monkeyc -v。用官方工具生成开发者签名密钥，将 CIQ_KEY 设置为仓库外 DER 私钥路径，不上传密钥。
2. 在根目录运行以下命令。每次构建都会重新生成地图，使用真实路线时要把上一节的 GPX、OSM、DEM、INTERVAL、SCALE 传给对应 make 命令。
```sh
make field
make app
# 在图形环境另一个终端启动 connectiq，待其就绪后分别执行
monkeydo build/field.prg fr255
monkeydo build/app.prg fr255
```
3. Data Field 优先用原厂跑步活动单字段整页布局。设计为读取活动位置，不接管按键或启动第二份记录。独立 App 不记录活动。跟随时红点居中，浏览时可以围绕选中的位置缩放，红点随 GPS 移动并可能离开屏幕。无位置显示 NO GPS，越界显示 OUT。连续 5 秒没有更新时，在下次重绘清除红点并显示 GPS STALE。
4. 模拟器先注入无位置、北纬 30 东经 120、沿示例轨迹移动、图外位置，检查状态、红点、缩放、裁切及峰值内存。真机再用本地路线核对五键、强光可读性、活动开始暂停保存、FIT 轨迹完整性和耗电。记录地区、固件、SDK 和设备包版本。
