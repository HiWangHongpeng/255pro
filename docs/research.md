# 第一阶段研究初稿

## 决策

优先在原厂活动里试验单字段矢量地图。地形提取和简化在电脑完成，手表仅投影位置、解码和画线。这样可以先检验保留原厂记录的核心需求，无需假设普通版存在可调用的原生底图。独立 App 用于测试交互和主动定位。原厂活动能否同时使用、实际调度及稳定性均需实测。

## 规格与证据边界

资料来自 Garmin 美国站的 [255](https://www.garmin.com/en-US/p/780139/)、[255 Music](https://www.garmin.com/en-US/p/780196/)、[955](https://www.garmin.com/en-US/p/777655/) 产品规格及 SDK 9.3.1 Device Reference。产品页包含系列变体，表中取非 S、非 Solar 版。955 的开发文档合列 Solar。用户设备地区和固件仍待核对。

|项目|[255](https://developer.garmin.com/connect-iq/device-reference/fr255/)|[255 Music](https://developer.garmin.com/connect-iq/device-reference/fr255m/)|[955](https://developer.garmin.com/connect-iq/device-reference/fr955/)|
|---|---|---|---|
|设备代号|fr255|fr255m|fr955|
|MIP 圆屏|260×260，64 色|260×260，64 色|260×260，64 色|
|输入|五键，无触控|五键，无触控|五键，触控|
|重量|49 g|49 g|52 g|
|标称 Memory/History|4 GB|4 GB|32 GB|
|连接规格|蓝牙、ANT+|蓝牙、ANT+、Wi-Fi|蓝牙、ANT+、Wi-Fi|
|多频 GPS、气压高度计|有|有|有|
|Data Field|256 KiB|256 KiB|256 KiB|
|Watch App|512 KiB|768 KiB|768 KiB|
|Audio Content Provider|未列出|512 KiB|512 KiB|
|原生 MapView 支持列表|未列出|未列出|有|

955 官方产品页列出内置地图、ClimbPro、训练准备程度和实时体力。产品功能不代表第三方应用可读取对应结果。普通版与 Music 标称存储相同，无法据此确认实际闪存型号、物理 RAM、射频芯片或 PCB 相同。运行内存上限按字节除以 1024，不能推算安装包或用户数据配额。

## 已核对的 API 限制

- [MapView](https://developer.garmin.com/connect-iq/api-docs/Toybox/WatchUi/MapView.html) 的 SDK 9.3.1 支持设备列表仅在上述三款中列出 955 / Solar。255 使用自带矢量数据和 Dc 画线。fr255 单字段布局为 260×260，四边均有遮挡标记。角落不能放关键提示。
- [Activity.Info.currentLocation](https://developer.garmin.com/connect-iq/api-docs/Toybox/Activity/Info.html#currentLocation-var) 可能为空，缺 Positioning 权限时总为空。Data Field 依赖原厂活动提供位置。独立应用使用 Position.enableLocationEvents，回调签名必须匹配 Position.Info 到 Void。
- 设备资源与编译器独立分发。仅安装 SDK 可进行通用编译，不能证明目标机兼容。

## 已核对的官方代码

查阅 [Garmin Connect IQ 官方示例快照](https://github.com/garmin/connectiq-apps/tree/e26454bff1ab9f9e04dce20b7f6b6d2f9cd7155c)。

- datafields/GenericAntPlusHeartRateField 的 View 注释说明 compute 与 onUpdate 异步，首次绘制可能尚未收到活动信息。因此初始化为空位置。示例使用 SimpleDataField，清单没有 fr255，不能证明本项目自绘 DataField 的定位权限或内存。
- device-apps/bluetooth-mesh-sample/source/ControlDelegate.mc 展示 onPreviousPage 和 onNextPage。这里仅在独立 App 使用，实际五键映射待测。
- 当前 316 段按每段 4 字节估算，纯整数字段约 1264 字节。数组引用、常量初始化、字节码、图形上下文和运行栈另计。须测冷启动和连续重绘峰值。

## 待取证清单

1. 从机身电子监管标签或对应地区手册取得 FCC ID，再到 [FCC](https://www.fcc.gov/oet/ea/fccid) 查授权、测试报告和 Internal Photos。逐个匹配标签、PCB 修订和射频测试范围。若照片保密，保留未知，不借用相近机型照片。
2. 在 [iFixit](https://www.ifixit.com/) 等查可识别型号的拆机图，记录原图出处、板号、芯片丝印与数据手册。仅有外观图或维修换屏视频不能确认存储和 SoC。开发无需拆表。

本轮 iFixit 的两个按型号构造的设备页返回 404，未获可核对主板修订的资料。这不能证明没有公开拆机。仍缺目标机监管标签，尚未完成 FCC 归属核验。
