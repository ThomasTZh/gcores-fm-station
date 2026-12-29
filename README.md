# GCores FM 电台扩展包

<p align="center">
  <a href="README.md">简体中文</a> · <a href="README.en.md">English</a>
</p>

本仓库是父级 Custom Radio 电台模组的一个小型扩展。它添加 GCores FM，并从公开广播当前所在的播放位置开始播放每个节目。本仓库不包含节目音频、电台图片，也不包含父级模组本身。

## 用途与现有缺口

父级 Custom Radio 电台模组能够播放网络电台流 [1]，但它总是从 HLS 播放列表的第一个分片开始。GCores FM 的节目较长，其官网会按节目发布时间计算播放位置，并在节目播放结束后循环。本扩展向父级模组提供一个从当前广播位置开始的播放列表，使电台接入节目时与官网听众所处的位置一致 [2]。

## 功能

- 通过父级模组的网络电台流列表（`streams.txt`）添加 `GCores FM`；父级模组会创建并管理相应的电台条目。
- 通过 GCores 的公开 API 解析最新的 GCores FM 节目，并从当前广播位置提供 `/live.m3u8`。
- 播放至节目末尾后回绕一次，并以 `#EXT-X-ENDLIST` 结束播放列表。
- 只在本地文件缓存节目元数据，即分片时长与地址；音频分片仍来自 GCores CDN。
- 默认只在本机回环地址上提供 `/health` 和 `/live.m3u8`。
- 包含针对播放列表解析、当前位置计算、回绕、缓存和 HTTP 行为的单元测试。

## 不适用范围与限制

- 需要单独安装父级 Custom Radio 电台模组。本仓库不安装独立的电台应用，也不修改父级模组的文件。
- 父级模组必须启用多电台模式，GCores FM 才会作为一个独立电台出现。
- 需要网络访问 GCores 的公开接口。这些接口可能发生变化或不可用；本仓库不缓存节目内容。
- 父级模组仅在 2.0.3 版上测试，其他版本未测试。
- 中继脚本仅在 Linux 和 Python 3.14.10 上测试；其他操作系统与 Python 版本未测试。
- 中继脚本默认绑定到 `127.0.0.1`，且没有身份验证。不要将其暴露给其他机器。
- 本仓库不包含 GCores 的图片，因此电台使用父级模组的默认图片。电台名称用于标识该公开服务；本项目是非官方的，与 GCores 无关联，也未获其认可。

### 已知问题：第二个原生电台语音（second native radio voice）

播放 GCores FM 时，偶尔会出现第二个原生电台语音。两个语音会同时播放同一节目，其中一个比另一个延迟约半秒。这是父级电台模组的间歇性问题，其他自定义电台也出现过；中继脚本与此无关。

解决方法：关闭电台再重新打开，或切换到其他电台后再切回。关闭电台会结束两个语音。

## 复现环境

| 项目 | 值 |
| --- | --- |
| 操作系统 | Linux，x86-64 |
| 语言运行时 | Python 3.14.10 |
| 父级模组 | Custom Radio 电台模组 2.0.3 版，支持网络电台流 |
| 直接依赖 | 仅 Python 标准库 |
| 数据 | 不打包节目文件；运行时获取 GCores 的公开元数据与分片地址 |
| 网络 | 可访问 GCores 的公开 API 与 CDN |

## 安装与运行

1. 获取本仓库并进入目录：

   ```bash
   git clone https://github.com/ThomasTZh/gcores-fm-station.git
   cd gcores-fm-station
   ```

2. 在默认回环地址上启动中继脚本，并保持其运行：

   ```bash
   python3 relay/relay.py --port 38467
   ```

3. 在第二个终端中检查中继脚本：

   ```bash
   curl -fsS http://127.0.0.1:38467/health
   ```

   预期输出：

   ```text
   ok
   ```

   然后检查播放列表：

   ```bash
   curl -fsS http://127.0.0.1:38467/live.m3u8 | head
   ```

   预期输出以 `#EXTM3U` 开头。首次请求可能需要几秒钟，因为中继脚本需要访问公开的 GCores API。

4. 将流条目添加到父级模组的网络电台流列表。[`examples/parent-stream-entry.txt`](examples/parent-stream-entry.txt) 中的一行是：

   ```text
   GCores FM=http://127.0.0.1:38467/live.m3u8
   ```

   将该行放入父级模组数据目录下的 `streams.txt` 文件。具体的数据目录位置取决于父级模组自身的安装方式。

5. 在父级模组的电台设置中启用多电台模式（`Multiple stations`），然后重启父级模组。父级模组会为该流创建并管理一个电台条目。选择 `GCores FM`，它应从当前广播位置开始播放。

如果 38467 端口已被占用，请改用其他端口启动中继脚本，并在流条目中使用同一个端口。

## 文件布局

| 组件 | 路径 | 内容 | 分类 |
| --- | --- | --- | --- |
| 中继脚本 | [`relay/`](relay/) | 提供当前位置播放列表与健康检查接口的本地 HTTP 辅助脚本 | 原创 |
| 中继测试 | [`relay/tests/`](relay/tests/) | 使用合成节目与 HTTP 请求的单元测试 | 原创 |
| 父级流条目 | [`examples/parent-stream-entry.txt`](examples/parent-stream-entry.txt) | 添加到父级模组流列表的一行配置 | 原创 |
| 父级电台模组 | 单独安装 | 显示并播放该流的宿主模组 | 第三方 [1] |
| GCores FM | 外部服务 | 运行时获取的公开节目与音频分片，不再分发 | 第三方 [2] |

## 验证结果

| 检查 | 命令或条件 | 结果 |
| --- | --- | --- |
| 单元测试 | `python3 -m unittest discover -s relay/tests -v` | 8 项测试通过 |
| 无缓存冷启动中继 | 无本地缓存；`python3 relay/relay.py --port 38469`；`GET /health` 与 `GET /live.m3u8` | 返回 `ok`；播放列表以 `#EXTM3U` 开头，以 `#EXT-X-ENDLIST` 结束 |
| 父级模组加载 | 在开发环境中使用父级模组 2.0.3 及一个网络电台流条目 | GCores FM 作为电台从流列表中加载 |
| 按本仓库从零安装父级模组 | 未重新执行 | 父级模组未随本仓库分发；需在可用的父级模组安装中按上述步骤操作 |

## 致谢

父级 Custom Radio 电台模组由 kunaiss 提供，是本项目使用的电台宿主与网络电台流支持来源。本仓库不再分发父级模组的代码。GCores FM 及其节目归 GCores 所有；本项目是非官方的。

## 参考资料

[1] [Custom Radio 电台模组，2.0.3 版](https://github.com/kunaiss/GTA-6-Custom-Radio-Station/releases/tag/v2.0.3)，作者 kunaiss，GPL-3.0-or-later 许可。

[2] [GCores](https://www.gcores.com/)，中继脚本定位节目所使用的公开服务。本项目与 GCores 无关联。

[3] [GNU 通用公共许可证第 3 版或任何后续版本](https://www.gnu.org/licenses/gpl-3.0.html)。

## 许可证

Copyright (C) 2026 ThomasTZh. 本仓库的原创文件包括 `README.md`、`README.en.md`、`THIRD_PARTY.md`、`.gitignore`、`examples/parent-stream-entry.txt`、`relay/README.md`、`relay/relay.py` 和 `relay/tests/test_relay.py`。这些文件依据 GNU 通用公共许可证第 3 版或任何后续版本 [3] 授权。详见 [`LICENSE`](LICENSE)。

父级 Custom Radio 电台模组是单独的项目，同样采用 GPL-3.0-or-later 许可，未包含在本仓库中。GCores FM 的节目、名称和图片未包含在内，归 GCores 所有。第三方归属信息见 [`THIRD_PARTY.md`](THIRD_PARTY.md)。
