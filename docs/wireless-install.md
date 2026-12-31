# FR255 没有数据线时怎样安装

**需要 Garmin 账号能使用 Connect IQ 开发者上传功能。** 先确认手机上的 Garmin Connect 已绑定普通版 Forerunner 255，蓝牙同步正常。手表本身不需要 Wi-Fi。安装时手机需要联网。安装后地图可离线运行。

在北京中心城区试跑，可选择[中心城二米版](beijing-center.md) **FR255-BJ-Center-Beta.iq**，约 86.80 MB。使用原厂运动的 **FR255 Pro BJ** 整页字段。内层比例尺显示 100 m，外层自动切回全市 200 m 比例尺。与旧版共用同一测试 ID，已有个人 Beta 请更新原测试条目。最低固件 25.02。尚未在普通版手表上安装验证。

若想始终保持同一比例尺，可用[全市海拔标注版](beijing-labels.md) **FR255-BJ-Labels-Beta.iq**，约 83.62 MB。选择 **FR255 Pro BJ**，不用导入 GPX。若商店拒绝大包，可尝试下方较小版本。若还要查看[西山 51 公里样本](beijing-west51.md)，可选 **FR255-BJ-20m-West51-Beta.iq**，全市与预装路线共用 FR255 Pro 字段。**FR255-BJ-West51-Beta.iq** 仅含山地路线走廊，不能用于城区自由看图。样本未实地核实，切勿用它安排出行。

若只测试西山样本的[沿线海拔数字](route-labels.md)，可选 **FR255-BJ-West51-Focus-Beta.iq**，约 394 KB。原厂活动里添加整页 **FR255 Pro**。这份小包只覆盖路线两侧各 250 米，与全市版共用测试 ID。

[20 米等高线版本](beijing-relief.md)沿用同一个测试 ID。自由看图选 **FR255-BJ-20m-Beta.iq**，活动里选 FR255 Pro BJ。全市加西山选 **FR255-BJ-20m-Xishan-Beta.iq**，活动里选 FR255 Pro。只需要西山路线两侧 250 米时可用 **FR255-BJ-Xishan-20m-Beta.iq** 小包。尚未确认大包能否上传或安装。

如果需要在全北京看图并沿预装路线导航，选择[合并版](beijing-combined.md)。城区可选 **FR255-BJ-4m-Ring-Beta.iq**，西山可选 **FR255-BJ-4m-Xishan-Beta.iq**。一次只选一份，与其他个人 Beta 互相替换。在下方第 5 步选择 **FR255 Pro**。进入活动后，未匹配路线时显示 BJ MAP。

希望在城区和郊区都看清道路时，可先试 **FR255-BJ-4m-Beta.iq**，约 57.03 MB。还未确认 Garmin 是否接受这么大的个人 Beta。若超出容量，城区测试可选 FR255-BJ-hd-Protected-Beta.iq，约 23.2 MB。更小的版本有 FR255-BJ-standard-Beta.iq（约 13.0 MB）或 FR255-BJ-lite-Beta.iq（约 4.0 MB）。四版与之前的香港 Beta 共用一个测试应用 ID，任选其一。已有测试版时请在原测试应用里更新。仓库提供源代码、构建命令和模拟器截图，安装包单独交付。

[单条 GPX 路线包](beijing-routes.md)另有 FR255-BJ-Ring-Beta.iq、FR255-BJ-Xishan-Beta.iq 和 FR255-HK-51km-Beta.iq。与北京全市版共用个人测试 ID，更新后只保留所选版本。三份路线包内置各自的路线，在下方第 5 步选 **FR255 Pro**。请在走廊范围内试用。

|手上的文件|使用方法|
|---|---|
|`FR255-BJ-4m-Beta.iq` 或其他北京版 IQ|用浏览器提交到自己账号的 Connect IQ 测试区，再选手表安装。保留原文件名和后缀。|
|`FR255-BJ-4m-Beta.prg` 或 `FR255-BJ-hd-Protected-Beta.prg` 或 `field.prg`|原厂活动的数据字段，有线安装时放入 `GARMIN/APPS`。|
|`app.prg`|独立看图应用。与原厂运动记录共存测试时选数据字段。|
|`GPX`|路线文件。用 Garmin Connect 导入路线不会安装本项目的等高线地图。|

## 首次无线安装

1. 在手表长按左侧中间的 UP，打开系统里的「关于」。本次北京 Beta 导出包针对普通版 `fr255`，安装清单最低固件版本为 25.02。设备、地区和账号是否受支持以 Garmin 的安装页为准。
2. 用手机浏览器将选定的包（例如 `FR255-BJ-4m-Beta.iq`） 保存到「文件」或「下载」。打开 [Garmin 官方应用提交入口](https://developer.garmin.com/connect-iq/submit-an-app/)，选择 **Submit an App**，或直接进入 [Connect IQ 上传页](https://apps.garmin.com/en-US/developer/upload)。使用与手表绑定的同一 Garmin 账号。如提示开通开发者资料或接受协议，请自行阅读并决定。手机网页缺少文件选择器时，可切换到桌面版网页或用电脑浏览器，手表无须连接电脑。
3. **确认勾选 Beta App**，选择 `.iq` 文件，按页面要求填写资料。上传前确认是测试版。若找不到 Beta 选项，先停止，避免公开提交。测试资料可使用北京模拟器截图，并保留地图来源署名。
4. 在同一账号的 **My Apps / 已上传的应用** 中打开自己的 Beta 详情页，选择下载或安装，选中 Forerunner 255。保持手机蓝牙和网络开启，回到 Garmin Connect 执行同步。按 Garmin 的说明，Beta 链接仅上传账号自己可见，无需在公开商店搜索。
5. 手表按右上 START，选跑步或越野跑，长按 UP，进入该运动的设置 → 数据页面 → 添加或编辑页面 → 单字段布局 → 数据字段 → Connect IQ → **FR255 Pro BJ**。不同固件菜单名称可能略有变化。它在原厂运动的数据页中，不会作为独立运动出现。
6. 户外等到 GPS 定位，确认可以进入数据页，开始短距离活动。练习分圈、暂停、恢复、结束、保存，再同步查看轨迹、心率和圈次。北京全市版无需选择路线。首次未定位时显示 BJ PREVIEW，中间红点出现后再核对当前位置。请勿把测试版作为唯一导航手段。

如果账号所在地区没有开发者入口、无法勾选 Beta，或设备不在兼容列表中，先核对账号地区和手表版本。另一种办法是借一根支持数据传输的 Garmin 四针线使用对应版本的 `.prg`。只支持充电的线不能传文件。手机蓝牙文件分享无法直接安装 `.prg` 或 `.iq`。

## 地图异常时

四米版全程用 200 m 比例尺。只有双层的城区增强版会自动切换，显示 BASE MAP 时使用全市底图，比例尺为 500 m。MAP EDGE 表示附近缺图。NO MAP 表示当前中心缺图，离开缺图区域后可以恢复。OUTSIDE BJ 表示超出网格。MAP OFF 表示本次活动的地图已关闭。若遇到这些情况，请先注意安全，切换到原厂数据页核实活动状态。请勿为恢复地图而重置进行中的活动。

## 更新与限制

已核对 SDK 9.3.1 导出的目标、文件和模拟器地图。未向 Garmin 上传，商店是否接受包体、对应地区可用性、蓝牙安装及真机运行均待确认。若提示签名或应用 ID 已被其他账号使用，需要在自己的开发者账号下用新 ID 重新构建。

维护者应保留原测试 ID 和开发签名私钥用于更新。私钥不能放入仓库、截图或上传表单。若重新建立不同的测试应用，请生成另一个独立 ID。构建方法见[北京全市地图](beijing.md)。默认的本地 PRG 编译可能使用一次性签名，不宜用作商店更新签名。

参考 [Garmin Beta Apps](https://developer.garmin.com/connect-iq/core-topics/beta-apps/) 和 [Garmin 发布说明](https://developer.garmin.com/connect-iq/core-topics/publishing-to-the-store/)。
