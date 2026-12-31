# 北京增强版 · 缺图与原厂记录

普通版 FR255 使用 **FR255-BJ-hd-Protected-Beta.iq**，按[无线安装步骤](wireless-install.md)接入原厂活动。IQ 文件 23,160,751 字节。中心城区约 4 米/像素，外围约 12 米/像素，等高距 40 米。[实测对比](beijing.md)说明区别与局限。当前北京全市字段适合熟悉区域的短测，不含 GPX 路线导航。

## 途中提示

|表盘|含义与处理|
|---|---|
|BASE MAP|城区增强图缺块或加载异常，按同一定位切换整屏到全市底图，比例尺改为 500 m。本次活动沿用该层，避免反复重试。|
|MAP EDGE|全市底图中心仍可用，周边缺图，勿把黑色区域当成空地。|
|NO MAP|网格内中心图块缺失，隐藏定位、比例尺及轨迹，只显示提示和原厂计时。移动到有图处可以恢复。|
|OUTSIDE BJ|超出图块网格。该边界与北京市界不同。|
|MAP OFF|全市图加载或绘图遇到可捕获异常，清空地图和历史位置。仅保留原厂计时，活动重置后再尝试加载。|

切换图层时清空当前字段内的轨迹点，字段不写入 FIT，不调用创建、停止或保存活动的接口。异常时可切换原厂页面确认计时，不建议中途重置。此保护无法处理进程被系统终止、内存耗尽、重启或断电。真机需确认固件的活动重置行为。

## 故障对照

在两台断网 FR255 模拟器同时输入相同的 96 秒合成 GPX，起播相差 2 毫秒。故障组使用独立应用 ID、临时签名，在临时索引中模拟三次图块缺失和一次查找抛出异常。没有损坏设备文件。正常组使用增强版导出程序。每秒采集四帧，按地点核对定位点、提示字形及可见路网。取样时刻见[完整记录](measurements/beijing/protection/report.json)。

|西城 · 回退|朝阳 · 缺邻块|海淀 · 缺中心|
|---|---|---|
|![全市底图](measurements/beijing/protection/fault-01.png)|![边缘提示](measurements/beijing/protection/fault-02.png)|![暂停绘图](measurements/beijing/protection/fault-03.png)|
|丰台 · 重新显示|石景山 · 异常|中轴 · 继续计时|
|![恢复](measurements/beijing/protection/fault-04.png)|![停用地图](measurements/beijing/protection/fault-05.png)|![临近结束](measurements/beijing/protection/fault-17.png)|

第 26.125 秒首次采到 MAP OFF，之后未见重试日志或红点。第 30 至 34 秒暂停期间计时不变，第 40 至 90 秒恢复后有 50 个不同读数。两组均生成 FIT，CRC 与双解码时序检查通过，均有一次手动分圈、一次暂停和恢复。两组活动摘要终点都与首圈终点一致，距最后记录约 2.74 公里。输入每 5 秒跨区跳跃，不能拿来估算实跑误差。另见[分圈对照](beijing-pair.md)。

|模拟器回放|计时内定位数|最长间隔|状态栏最高读数|
|---|---:|---:|---:|
|对照用正常组|37|10 秒|119.0 kB|
|对照用故障组|40|9 秒|119.2 kB|
|最终包 18 点复测|39|9 秒|119.0 kB|
|最终包连续跨块|20|7 秒|119.0 kB|

## 最终导出包

对照后移除了 SDK 9.3.1 提示不可到达的空值分支，重新导出并从最终 IQ 解出程序独立复测。最终程序与对照用正常组的程序校验值不同，两者地图资源一致。使用缓存中的北京 OSM 提取文件和九个高程文件重新生成 900 块全市底图和 1,122 块城区详图，索引、XML 与位图的组合校验值和交付版本相同。每次导出会核对图块、文件名、PNG 解码、尺寸、调色板、坐标和索引。新制图报告还会记录资源校验值，旧报告缺少此值时不能识别同规格图块对调。

- [北京 18 点](measurements/beijing/protected-release/trial.json)的道路匹配评分均为 1.0，起播 4 秒后 368 帧均有红点。状态栏共采 384 次。活动摘要终点与首圈终点一致，距最后记录约 2.74 公里。
- [四块交界](measurements/beijing/protected-release/crossing/trial.json)使用每秒 3 米的合成直线。起播 4 秒后 368 帧均匹配道路且有红点，横向从 −33 到 +34 像素，共 68 个不同位置，经过零点且无倒退。末段保留青色轨迹。计时内定位间隔超过 5 秒共 12 次，最长 7 秒。最后定位与末圈终点一致，距活动摘要终点 249.96 米，摘要终点仍与首圈终点相同。
- 内存是模拟器采样显示值，可能遗漏瞬时峰值。保存成功和校验通过不能证明逐秒记录、心率、真实圈次、低电量下稳定性或 Garmin Connect 同步。仍需真机有无地图的配对验证。

## 复查方法

先按[制图说明](beijing.md)构建增强版并安装回放依赖。以下使用新的输出目录，重新运行前请归档旧记录。故障程序仅在隔离的模拟器中运行，禁止当作安装包使用。

```bash
python -m tools.beijing_resources build/bj-hd
bash tests/beijing_sim.sh build/bj-hd sites
python -m tools.beijing_trial build/bj-hd/run --review build/bj-hd/screens
bash tests/beijing_sim.sh build/bj-hd seam
python -m tools.beijing_trial build/bj-hd/seam --scenario seam --review build/bj-hd/crossing
bash tests/beijing_fault_build.sh build/bj-hd
bash tests/beijing_pair.sh build/bj-hd --fault
python -m tools.beijing_fault build/bj-hd build/fault-review
python -m tools.beijing_fault_report build/protection.html --source build/fault-review
```

最后一条省略 --source 参数时用仓库内已核对的截图生成离线对照页。地图 © [OpenStreetMap 贡献者](https://www.openstreetmap.org/copyright)，ODbL，由 Geofabrik 提取。高程来自 AWS Terrain Tiles Skadi。
