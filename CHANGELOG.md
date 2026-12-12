# 更新记录

每一批的样本、做法、验证和限制详见 [docs/named-tool-guide.md](docs/named-tool-guide.md) 对应章节。“编译通过”指在 Micro/WIN SMART 里编译无报错（手动确认）。

## 2026-11-02

- 第三十一批：没有 PROFINET 表的工程（hw_B_SR60 及从它派生的工程）加 Modbus 库不再报“符号表结尾未知”。新例子 `add_modbus_library_hw_b.json`，在 Micro/WIN 里编译通过。
- 第三十批：`symbol_edits` 可以改 I/O 符号的名字和注释（地址、删除仍由硬件决定，不能改）；在用的 I/O 符号改名时程序引用一起改。新例子 `io_symbols.json` 生成的工程在 Micro/WIN 里编译通过。
- 第二十九批：新增符号可加 `"overlap": true` 允许地址重叠（如给字里的一位起名）；新配置项 `delete_symbol_tables` 删除整张符号表；复制模块的子程序改用工程里最新的修改时间；并联短分支改成触点靠左、导线补在右边（Micro/WIN 自己的画法）。指令模板和 6 个例子重新生成，离线编译对比逻辑不变；新例子 `symbol_cleanup.json`；`symbol_cleanup.smart` 和 `new_features.smart` 在 Micro/WIN 里编译通过。
- 第二十八批：改名程序里在用的符号。以前会被拒绝；现在 `symbol_edits` 的 `rename` 会把所有程序块里引用这个名字的地方一起改掉（Micro/WIN 自己改名不会同步程序）。按用户在 Micro/WIN 里做的样本 `sample37a_symbols_renamed.smart` 核对：改名的网络和符号表逐字节一致；离线编译通过。例子 `symbol_rename_used.json` 生成的工程在 Micro/WIN 里编译通过。
- 修正常闭触点：工具写常闭（`"!地址"`）时只改了单元类型（21），显示标记还是常开的空格，Micro/WIN 因此画成常开。现在标记一起写成 `/`，和 Micro/WIN 自己画的 1187 个常闭一致。受影响的指令模板和 9 个例子已重新生成（每处只是空格变 `/`）；测试加了检查：所有常闭单元必须带 `/`。已在 Micro/WIN 里打开 `extended_features.smart` 确认常闭显示为 `|/|`。
- 第二十七批：新建子程序（`new_pous`）、往子程序追加网络（`sbr_networks`）。新建的结果和 Micro/WIN 样本 36b 逐字节一致（工程名、时间除外）；例子 `new_subroutine.json` 生成的工程在 Micro/WIN 里编译通过。
- 项目定名 smartlad（pyproject 包名同步修改），项目文件夹改名为 `smartlad`。
- 审计文件（`*.audit.json`）的 `output` 只写文件名，不再写本机绝对路径；已有的 36 份审计同步修改。
- 公开版全面测试：
  - 自动部分：`tests/test_public.py` 和 `private/tests/` 三套测试通过；87 个公开工程都能解析；命令行入口（拒绝覆盖、重新生成）正常；用 `com-compile-research` 的官方 COM 汇编器编译全部公开工程，226 个可识别网络没有一个被拒绝（另有 536 个网络该汇编器不认识，未覆盖）。
  - 编译通过：`samples/instruction_template.smart`（含 MAIN 网络 36 的 `MOV_DW &VB200`，取地址用在 MOV_DW 上首次正式编译确认）、`samples/sample30.smart`（改名后的 I/O 符号 `WATCH01_____________` 地址仍是 I13.3），以及 `examples/output/` 下的 `complete_demo`、`new_features`、`new_instructions_and_params`、`add_modbus_library`、`module_base`、`delete_subroutine`、`hex_constants`、`pn_change_cpu_st60`。
  - Micro/WIN 编译后保存的模板和 sample30 留在本地 `private/micro-win-saved/`，仓库里保留工具生成的原文件（测试要求逐字节可重建）。检查时请先复制一份再打开。
- 公开版不再依赖客户工程：
  - 指令库的基础工程换成 `samples/instruction_template.smart`，由 `examples/named/instruction_template.json` 在公开样本 `hw_B_SR60` 上生成。全部 35 个例子用它生成的结果，与用原客户工程作模板时逐字节相同，所以不需要重新编译。
  - 解析代码从 `decode_a1.py`（里面写死了客户工程路径）改为新的 `src/smart_decode.py`；`decode_a1.py`、`generate_mov_network.py` 移到 `private/src/`。
  - 例子全部改用公开样本作源（PN、硬件类用硬件相同的 sample30，模块类用新加的 `module_base.json`），输出和审计放在新的 `examples/output/`，审计里都没有 `needs_official_compile`。
  - 44 个公开样本里客户工程留下的图表条目和工程名做了等长替换（原件在 `private/samples_original/`）；核对过替换前后生成结果一致。
  - 测试合并为 `tests/test_public.py`：模板自我重建、35 个例子逐字节回归、公开样本上的 Micro/WIN 逐字节复现、77 个负例。原三套测试（基于客户工程）移到 `private/tests/`，照样通过。
  - 客户工程及其派生文件（A1_*、NEW_*、official_* 编译工程、旧例子、`examples/generate`、`examples/legacy`、文档历史章节）移到 `private/`，`.gitignore` 排除。
- 文件夹和文件名改为英文：`测试工程/` → `samples/`，文档、测试报告、示例配置和样本工程都换成英文名，代码、测试、配置里的引用同步改好；对照表见 [docs/renamed-files.md](docs/renamed-files.md)。三套测试通过，35 个命名配置重新生成与原记录逐字节一致。
- 整理为开源项目布局：代码移到 `src/`，测试到 `tests/`（报告在 `tests/reports/`），配置到 `examples/`，文档到 `docs/`，官方样本移进 `samples/`。
- 新增 `README.md`、`CHANGELOG.md`、`.gitignore`、`pyproject.toml`。
- 示例配置里的 `source`/`output` 改为相对新位置；代码里的项目根目录改为 `src/` 的上一级。功能不变，三套测试通过。

## 2026-11-01

- 第二十六批：一次删两个模块的样本，确认每个空槽位都留各自模块的标记。
- 第二十五批：改子网掩码样本与工具结果逐字节一致，`profinet_mask` 不再需要编译确认。
- 第二十四批：带 PN 的工程可换成 SR30、ST60；ST60 也可用于不带 PN 的工程（编译通过）。
- 第二十三批：PN 传送区逐个增、删、改名、改长度，最多 8 个；删扩展模块（编译通过）。
- 第二十二批：改 PN 传送区起始地址和长度（编译通过）。
- 第二十一批：改 PROFINET 的 IP、子网掩码、网关（编译通过）。
- 第二十批：改 PROFINET 设备名（编译通过）。
- 第十九批：带 PROFINET IDevice 的工程换 CPU（编译通过）。
- 第十八批：换 CPU、加减扩展模块（编译通过）。
- 第十七批：给工程加 Modbus 库（编译通过）。

## 2026-10-31

- 第十六批：删除子程序（编译通过）。
- 第十五批：十六进制常数（编译通过）。
- 第十四批：计数器、SR/RS 的输入用并联（编译通过）。
- 第十三批：MAIN 临时变量接 STRING 输入（编译通过）。
- 第十二批：在子程序里调用另一个子程序（编译通过）。
- 第十一批：子程序已有程序时在中间插参数（编译通过）。
- 第十批：给已被调用的子程序加参数（编译通过）。

## 2026-10-30

- 第三批至第九批：sample 30~33 的新指令、参数类型、调用框、能流输入、常数实参（均编译通过）。

## 2026-10-29

- 推荐入口改为 `smart_named.py`（命名配置）；扩展指令、比较触点、I/Q/M 区、符号、改删网络、业务模板、地址冲突检查和离线模拟；第二批（并联分支、N/NOT、符号改删、子程序网络改删、网络注释）编译通过。

## 2026-10-28

- 解析 `.smart` 文件结构，完成常数修改、单网络生成、`smart_generate.py` 编码配置入口。
