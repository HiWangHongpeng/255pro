# 第一阶段研究初稿

## 决策

优先在原厂活动里试验单字段矢量地图。地形提取和简化在电脑完成，手表仅投影位置、解码和画线。这样可以先检验保留原厂记录的核心需求，无需假设普通版存在可调用的原生底图。独立 App 用于测试交互和主动定位。原厂活动能否同时使用、实际调度及稳定性均需实测。

## 规格与证据边界

下表是待核对工作表。255 普通版的屏幕、按键和预算取自项目输入，其余为产品资料核查线索。本轮未取得产品规格原页、FCC 内部照片或可比拆机资料，不能据此确认芯片、存储容量或主板相同。

|项目|255 普通版|255 Music|955 标准版|
|---|---|---|---|
|屏幕与输入|260×260、64 色、五键|待核对同尺寸 MIP、五键|待核对 260×260 MIP、触控及五键|
|音频|区分手机遥控与本地播放，按无离线音乐设计|核对离线音乐、蓝牙音频与 Wi-Fi 同步|核对离线音乐与 Wi-Fi|
|导航|按路线线迹设计|核对路线线迹和转向提示|核对内置地图、路由与 ClimbPro|
|传感器|核对多频 GNSS、气压高度计|分别核对规格与地区差异|核对多频 GNSS、气压高度计、触控硬件|
|训练能力|核对固件支持的训练状态|按固件单列|核对训练准备程度、实时体力|

普通版代号暂用 fr255。512 KB Watch App 和 256 KB Data Field 是项目预算，待设备包核实。运行内存、可安装程序大小、用户存储和物理 RAM 是四个不同指标。不能从音乐功能推算闪存容量，不能从相同分辨率推算处理器，也不能从菜单缺失推断无线硬件缺失。

## 已核对的官方代码

查阅 [Garmin Connect IQ 官方示例快照](https://github.com/garmin/connectiq-apps/tree/e26454bff1ab9f9e04dce20b7f6b6d2f9cd7155c)。

- datafields/GenericAntPlusHeartRateField 的 View 注释说明 compute 与 onUpdate 异步，首次绘制可能尚未收到活动信息。因此初始化为空位置。示例使用 SimpleDataField，清单没有 fr255，不能证明本项目自绘 DataField 的定位权限或内存。
- device-apps/bluetooth-mesh-sample/source/ControlDelegate.mc 展示 onPreviousPage 和 onNextPage。这里仅在独立 App 使用，实际五键映射待测。
- 当前 316 段按每段 4 字节估算，纯整数字段约 1264 字节。数组引用、常量初始化、字节码、图形上下文和运行栈另计。须测冷启动和连续重绘峰值。

## 待取证清单

1. 从 [Garmin 产品页](https://www.garmin.com/) 和 [手册](https://www8.garmin.com/manuals/) 分别记录三款的地区 SKU、硬件型号、固件和发布日期，排除 255S 与 Solar 混入。以 [设备参考](https://developer.garmin.com/connect-iq/reference-guides/devices-reference/) 和 SDK 设备包交叉检查颜色、API 级别和各类应用预算。
2. 对照 [Activity.Info](https://developer.garmin.com/connect-iq/api-docs/Toybox/Activity/Info.html)、[DataField](https://developer.garmin.com/connect-iq/api-docs/Toybox/WatchUi/DataField.html)、[Position](https://developer.garmin.com/connect-iq/api-docs/Toybox/Position.html) 核对 currentLocation 的权限、空值、位置质量、刷新频率和应用类型限制。另查 MapView 支持列表，不预设原厂地图接口可用。
3. 从机身电子监管标签或对应地区手册取得 FCC ID，再到 [FCC](https://www.fcc.gov/oet/ea/fccid) 查授权、测试报告和 Internal Photos。逐个匹配标签、PCB 修订和射频测试范围。若照片保密，保留未知，不借用相近机型照片。
4. 在 [iFixit](https://www.ifixit.com/) 等查可识别型号的拆机图，记录原图出处、板号、芯片丝印与数据手册。仅有外观图或维修换屏视频不能确认存储和 SoC。开发无需拆表。

上述待取证链接仅为查阅入口。本次访问相关站点时网络代理返回 403。
