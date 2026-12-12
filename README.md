# smartlad

[下载 v0.26.0 工具包](https://github.com/taozhejun/smartlad/releases/download/v0.26.0/smartlad.zip) · [全部版本](https://github.com/taozhejun/smartlad/releases) · [MIT](LICENSE)

## 支持版本与验证范围

| 项目 | 版本与范围 |
| --- | --- |
| 原厂软件 | 开发机安装 **STEP 7-Micro/WIN SMART V2.5**，工具处理 S7-200 SMART 的 `.smart` 工程。 |
| PLC 机型 | CPU 切换支持 ST40、ST60、SR30、SR40、SR60。 |
| 运行环境 | Python 3.12 及以上，已用 3.14 测试。离线编辑只需标准库。 |

40 份配置均可逐字节复现参考工程。已有示例的原厂编译记录见[更新记录](CHANGELOG.md)，未逐项核实编辑器小版本。其他版本兼容性未验证。

SMART 离线工程工具（名字取自 SMART + LAD 梯形图）。

离线修改西门子 S7-200 SMART（STEP 7-Micro/WIN SMART）`.smart` 工程文件的 Python 工具。用一份 JSON 配置描述要做的改动（按名称写指令、子程序、符号、硬件、PROFINET 设置），工具直接改写工程文件，再交给 Micro/WIN 打开、编译。

- **纯离线**：不启动 Micro/WIN，不调用 COM，不连接、也不下载 PLC。
- **只用标准库**：不需要安装第三方包。
- **以样本为准**：每项功能都按 Micro/WIN 自己存的“改前/改后”样本做，能逐字节对上才算数；推出来的地方会在审计文件里标出，等 Micro/WIN 编译确认。

> 本项目与西门子公司无关。S7-200 SMART、STEP 7-Micro/WIN SMART 是西门子的商标。生成的工程请先在 Micro/WIN 里编译、核对后再用于设备。

## 能做什么

| 类别 | 内容 |
|---|---|
| 程序 | 按指令名生成梯形图网络（触点、线圈、比较、定时器、计数器、传送、运算等）；并联分支；往 MAIN 或子程序追加网络；改、删网络；网络标题和注释 |
| 子程序 | 新建（空子程序，和 Micro/WIN 新建的逐字节相同）、复制、删除子程序；增删改参数（全部参数类型）；生成和更新调用框；子程序里调子程序 |
| 符号 | 新建符号表，增、改、删符号 |
| 库 | 加 Modbus RTU 主站库 |
| 硬件 | 换 CPU（ST40/ST60/SR30/SR40/SR60）；加减扩展模块（18 种） |
| PROFINET | 带 IDevice 的工程换 CPU；改设备名、IP、子网掩码、网关；传送区增、删、改名、改长度（最多 8 个） |
| 检查 | 地址冲突检查；离线逐扫描模拟（`smart_sim.py`）；每次生成都写一份审计文件 |

详细功能和每批的验证记录见 [docs/overview.md](docs/overview.md) 和 [docs/named-tool-guide.md](docs/named-tool-guide.md)。

## 快速开始

需要 Python 3.12 或更新（全部测试在 3.14 上跑过）。在项目根目录执行：

```bash
python -X utf8 src/smart_named.py quickstart.json
```

首次运行会在根目录生成 `demo.smart` 和 `demo.audit.json`。可在 Micro/WIN SMART 中打开工程核对修改。再次运行时请先在 `quickstart.json` 中换一个输出名。

下面是同一份配置，路径相对于根目录的 `quickstart.json`。

```json
{
  "source": "samples/sample30.smart",
  "output": "demo.smart",
  "profinet": {"name": "plc200-line2", "ip": "192.168.2.50", "gateway": "0.0.0.0"}
}
```

- `source`、`output` 相对配置文件所在的目录。
- 工具不覆盖已有文件：输出或审计文件已存在时会拒绝，换个输出名即可。
- 生成后会在输出旁边写一份 `.audit.json`，里面有改动明细、提醒，以及 `needs_official_compile`（还没经 Micro/WIN 编译确认的功能）。

`examples/named/` 里每个 `*.json` 都是一个能直接运行的例子，对应文档里的一批功能；它们的输出和审计文件已放在 `examples/output/`（再跑一遍前先把同名输出挪开）。全部例子都以 `samples/` 里的公开样本为源，不需要任何客户工程。

## 目录结构

```text
.
├── src/                      # 工具代码
│   ├── smart_named.py        # 主入口：命名配置 → 改写 .smart 工程
│   ├── smart_sim.py          # 离线梯形图模拟器
│   ├── smart_generate.py     # 底层入口：编码配置（复制参数子程序等）
│   ├── smart_writer.py       # 单元编码、原样重建
│   └── smart_decode.py       # .smart 二进制解析：decode(path)
├── tests/                    # test_public.py（离线测试）+ reports/ 测试报告
├── examples/
│   ├── named/                # smart_named.py 的配置示例
│   └── output/               # 例子的输出工程和审计文件（测试逐字节核对）
├── docs/                     # 使用说明、功能总览、待做样本清单
├── samples/                  # Micro/WIN 样本和指令模板 instruction_template.smart（测试依赖）
```

## 测试

```bash
python -X utf8 tests/test_public.py
```

测试全程离线（约 2 分钟）：指令模板能逐字节重建自己；`examples/named/` 的每个例子重新生成后和 `examples/output/` 逐字节一致；再拿工具结果和 `samples/` 里的 Micro/WIN 样本逐字节比对，外加 85 个错误配置必须被拒绝。报告写到 `tests/reports/`。

## 指令模板

生成梯形图时，工具从 `samples/instruction_template.smart` 里取指令单元和操作数的原样字节。这个模板由 `examples/named/instruction_template.json` 在公开样本 `hw_B_SR60.smart`（Micro/WIN 新建的空工程）上生成，内容和早期用作模板的已编译工程逐字节相同，所以不需要另外编译确认。重建：先挪开现有模板，再运行

```bash
python -X utf8 src/smart_named.py examples/named/instruction_template.json
```

## 验证状态

- “编译通过”指生成的工程在 Micro/WIN SMART 里编译无报错，由维护者手动确认。
- **还没有任何生成的工程下载到 PLC 实机运行过**，实机行为未验证。
- 审计文件里的 `official_compile_verified`、`plc_runtime_verified` 字段如实标出这两点。

## 参与

新功能的做法固定为：

1. 在 Micro/WIN 里做“改前”“改后”两个样本，放进 `samples/`；
2. 比对两者的差异，在 `src/smart_named.py` 里实现，结果要和“改后”样本逐字节一致；
3. 在 `tests/test_public.py` 里加比对用例，测试要通过；
4. 生成一个编译工程，在 Micro/WIN 里编译确认后，把功能记入 `COMPILED_FEATURES`；
5. 在 `docs/named-tool-guide.md` 末尾按批次写清样本、做法、验证和限制。

还缺哪些样本见 [docs/sample-todo.md](docs/sample-todo.md)，改动记录见 [CHANGELOG.md](CHANGELOG.md)。

## 许可

本项目自有代码采用 [MIT 许可证](LICENSE)。第三方组件和商标归各自权利人所有。使用原厂开发环境需自行安装并取得授权。
