# 第三阶段实测 · Mojstrovka

**模拟器里的地图字段和活动记录可同时工作。** 下文保留早期版本的按键行为与截图，当前操作见[独立应用平移与回中](pan.md)。本次完成了从输入 GPX 到保存并解析 FIT 的闭环。没有接触物理手表，仍需验证实际跑步或越野活动配置、卫星失锁和原厂同步。此路线不适合评估高程精度或实际导航。

|Data Field 跟随|独立应用平移|独立应用放大并居中|
|---|---|---|
|![字段](fr255-field.png)|![平移](fr255-app.png)|![放大](fr255-zoom.png)|

上图为 fr255 模拟器抓屏。棕色为等高线，绿色为小径，白色为其他道路，青色为 GPX，红点为回放位置。靠近地图边缘时缺图区域显示黑色。道路和小径数据 © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)，ODbL。

## 数据与地图

- 斯洛文尼亚 Vršič 山口附近的 [gpxpy 公开样本](https://github.com/tkrajina/gpxpy/blob/f8a8a9c9f0086ebc65f5c7ffb22deace91e172bf/test_files/Mojstrovka.gpx)，184 点，按坐标折线约 2.70 km。原文件大量重复 1901 年时间，采集设备与原始日期未核实。仅在 play.gpx 副本中改为每秒一点，合计 183 秒。不可据此推算速度、训练负荷或比赛成绩。
- [AWS Terrain Tiles](https://registry.opendata.aws/terrain-tiles/) 的 Skadi N46E013，裁剪后 52 行 70 列，1407–2153 m。另用 [Copernicus DEM GLO-30](https://registry.opendata.aws/copernicus-dem/) 同瓦片交叉检查。GPX 点双线性采样结果如下，均为绝对差，未做垂直基准转换。两份 DEM 可能共享上游数据。
- OSM API 取经度 13.734–13.753、纬度 46.426–46.440 的 XML。实测 SHA-256 为 `5eabf0094689607ac7b97c27b1ef3819c11121587c94271dde56c3bdc71c6651`。本地缓存，重新下载可能变化。
- 4 m/像素，1024 m 见方，等高距 40 m。默认 0.65 像素容差产生 998 段，超过保护阈值。对该样本改为 1 像素后共 793 段（等高线 320、道路 98、小径 286、路线 89），最密块 65 段。未修改全局上限。轨迹绕行所以折线长度大于图宽。

|比较|中位数 (m)|P95 (m)|
|---|---:|---:|
|Skadi 与 GPX|195.34|312.52|
|Copernicus 与 GPX|193.11|323.27|
|Skadi 与 Copernicus|3.26|48.77|

两份 DEM 沿线均落在约 1600–1740 m，GPX 自带高程最高 2057 m。可能存在水平定位或海拔偏差，单凭这个样本无法判因。等高线只从 DEM 生成。下一轮应用带可靠时间和海拔参考的路线交叉验证。

![Python 整图预览](mojstrovka.png)

## 记录与地图共存

1. 使用官方 9.3.1 编译器、fr255 设备资料和 9.3.0 模拟器。交互测试使用额外打印 timerState、timerTime、投影点及 usedMemory 的临时字段副本，交付构建不含位置日志。字段仅消费 Activity.Info，未启动独立定位或第二份记录。
2. 在 Simulation → Activity Data 选择 FIT/GPX Playable File，载入 build/real/play.gpx，按 Start 并播放。执行手动 Lap、暂停、恢复、再分圈。播放完毕按 Stop、Save。实际收到 183 次非空位置回调。暂停时 timerTime 保持不变，地图继续跟随。输入结束后位置为空，计时继续至手动停止。
3. 从模拟器的 GARMIN/Activities 目录取得本次新生成的 6750 字节 FIT。CRC 校验通过，损坏一个字节的反例被拒绝。1 次活动、1 个 session、4 圈（2 圈手动）、6 个计时事件。总时长 195.984 秒，计时 181.984 秒，相差 14 秒。总时长包含播放结束后手动停止前的时间。
4. 128 条有坐标的记录按最近 GPX 点匹配，索引从 0 至 183 无倒序。相邻索引增量 1、2、13 分别出现 82、44、1 次。最大最近点差约 0.011 m，反映模拟坐标转换精度。记录有抽样和间断，不能声称逐点无损。未设无字段对照组，不能归因于具体采样策略。
5. 独立 App 另行播放同一文件，模拟器按 UP 放大，START 切换 E/W，UP 平移，再用 START 切到 N/S、DOWN 平移。回到 ZOOM 改变倍率后红点回到中心。独立 App 本身不录制。Data Field 保留原厂按键用途，未添加手动平移。

## 内存与验证边界

|入口|普通交互运行观察|单元测试逐帧最大 usedMemory|设备预算|
|---|---|---:|---:|
|Data Field|有定位的 compute 日志最大 16,856 B|55,624 B|256 KiB|
|Watch App|模拟器状态栏约 16.5 kB|56,736 B|512 KiB|

单元测试在 9.3.0 镜像分别运行，每个入口 3 项通过。184 个位置逐帧校验投影（每轴允许 1 像素误差），183 次位置变化，中段插入空位置再恢复。另测图外状态、缩放上下限和平移。自动测试直接调用方法，使用离屏画布及样本数组。测试运行时报告约 8 MiB 内存池，不能用 freeMemory 推断手表余量。以上为采样，未测瞬时分配峰值、长期泄漏或耗电。

## 复现

在仓库根目录按 README 安装依赖。以下命令分别生成地图、交叉核对 DEM、生成普通 PRG、运行无界面测试。最后两步需要已配置的云端 SDK 或 Docker。make real-sim 不自动操作活动窗口或生成活动 FIT。

```sh
make real
CHECK_ELEVATION=1 make real
make real-build
make real-sim
```

按上文交互步骤保存活动后，把新 FIT 放到 build/real/record.fit，执行以下命令。校验器针对完整播放、暂停恢复和手动分圈的本样本。重复经过同一坐标的其他路线可能需要不同的匹配规则。

```sh
python -m pip install fit-tool==0.10.0
python tools/check_fit.py build/real/record.fit build/real/route.gpx
```

真机仍需用本地路线，分别在有、无地图字段下跑同一路段。记录地区、固件、定位模式和记录频率，检查原厂整页显示、自动暂停、手动分圈、停止保存、Garmin Connect 同步及 FIT 间隙。勿把示例 GPX 用作导航。
