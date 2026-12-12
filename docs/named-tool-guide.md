# SMART 命名配置工具：先看这里

> 2026-11-02 公开版：指令库的基础工程换成 `samples/instruction_template.smart`（公开样本 hw_B_SR60 上生成，单元与原客户工程逐字节相同），例子全部改用公开样本作源、输出在 `examples/output/`，测试合并为 `tests/test_public.py`。下文各批写到的编译工程（A1_*、NEW_* 等）大多以客户工程为源，现在都在 `private/samples/`，不发布；文中 `samples/A1_…`、`samples/NEW_…` 即指那里。“模板”在 PN、硬件各批里指当时带 PN 的客户工程，公开例子改用硬件相同的 sample30。

> 2026-11-02 目录整理：代码在 `src/`，测试在 `tests/`，配置在 `examples/named/`（命名配置）（编码配置在 `private/examples/generate/`），文档在 `docs/`，官方样本移进 `samples/`。同日文件名改为英文：`测试工程/` → `samples/`，`命名配置_完整业务.json` → `complete_demo.json` 等，对照表见 [renamed-files.md](renamed-files.md)。历史章节里的旧路径指整理前的平铺目录。

本阶段入口为 `smart_named.py`，保留原 `smart_generate.py` 及所有原工程。全程纯离线，不启动 GUI/COM，不连接或下载 PLC。

## 运行

在项目根目录执行：

```text
python -X utf8 src/smart_named.py examples/named/complete_demo.json
python -X utf8 tests/test_public.py
```

配置里的 `source`/`output` 相对配置文件所在目录（`examples/named/` 里写 `../../samples/...`）。

完整样例已经生成：`examples/output/complete_demo.smart`（开发时的编译工程是 `private/samples/A1_NAMED_COMPLETE_V2.smart`）。再次生成前，修改配置中的 output 为另一个文件名；工具拒绝覆盖已有工程或审计文件。

自动报告：`tests/reports/test_public.json`。
工程审计：`examples/output/complete_demo.audit.json`。

## 命名指令

配置的 instructions 数组支持对象或如下文本行：

```text
instruction ADD_I enable SM0.0 IN1 12 IN2 VW4600 OUT VW4602
```

enable 支持 V 位地址、T/C 状态位以及 SM0.0（绑定基线已有 Always_On 符号）。前缀 `!` 表示常闭；数组表示串联。此版不接收任意符号和任意内存区域。edge=true 在完整串联条件之后增加 P，不是只对第一个启动触点取沿。

| 指令 | 命名参数 | 范围 |
|---|---|---|
| ADD_I | IN1, IN2, OUT | IN1 为有符号16位整数或 VW；IN2/OUT 必须 VW |
| MOV_B | IN, OUT | VB 地址 |
| MOV_W | IN, OUT | IN 为有符号16位整数或 VW；OUT 为 VW |
| MOV_DW | IN, OUT | VD 地址 |
| MOV_R | IN, OUT | IN 为有限实数常量；OUT 为 VD |
| TON、TOF、TONR | T, PT | 定时器地址与非负预置整数 |
| CTU | C, PV, CU, R | 计数器、预置值、计数条件、复位条件 |
| CTD | C, PV, CD, LD | 计数器、预置值、减计数条件、装载条件 |
| CTUD | C, PV, CU, CD, R | 加/减/复位各自独立输入行 |
| SET、RESET | OUT, N | V 位地址，当前 N 必须为1 |
| COIL | OUT | V 位地址 |
| INC_W | IN, OUT | VW，可配置 edge=true |

每条指令生成一张独立 LAD-only 网络。取真实功能块主行及续行，清除继承的竖线，不复制同一模板网络中的其他功能块。计数器分别成网，保留全部输入行与末尾续行。模板库为 `samples/instruction_template.smart` 中的已见记录（最初取自客户工程，2026-11-02 起换成逐字节相同的公开模板）；未注册的指令会报错，不猜编号。

## 模块复制与调用

modules 使用 source_pou、name、bindings。bindings 的键为真实调用接口标签，例如 module_base 里 SBR_0 的 InWord/Count/OutWord。值为地址、符号或（`In` 开头的输入）常数。

支持不同 CP936 字节长度的新名称，1至23字节。样例生成“泵”“MotorModuleLong”“动作累计模块”。块头名称长度、POU Symbols 条目长度和调用24字节标签同步更新，SBR编号一致。声明POU数量从源 MAIN 前2字节读取后递增，不使用扫描候选数。原网络、参数声明与未知数据保留；不是重新生成任意类型接口。

当前模块调用沿用匹配模板的常开条件。样例对应 Always_On。暂未提供自定义模块调用条件字段、无参数模块接口、BOOL/REAL混合参数定义或自动库内存分配。

## 一份配置生成业务

business 字段见 `complete_demo.json`。13张网络顺序为：报警手动复位；满足许可条件的上升沿置位运行；停止/外部故障/完成分别复位运行；运行且未完成时 TON；超时或故障置位报警；报警复位运行；运行上升沿 INC_W；状态默认0、运行写1、报警最后写2。

运行位使用S/R保持。停止、完成、故障优先于启动；报警保持到reset，持续故障优先于reset。启动条件恢复时若start仍保持，完整条件的P可能再次启动；需要“启动按钮必须先释放再按下”的项目，应另行增加启动边沿记忆策略。

动作计数为有效运行开始次数，WORD回绕；不计完成次数，不自动清零。timeout_ticks 是定时器预置刻度，实际时间基准取决于所选定时器，请在官方软件核对。此工具不自动验证CPU型号的定时器合法范围/时间基准，也不保证本示例V区、T/C地址与实际项目无冲突。示例尚未加上电初始化，运行位与报警的上电保持行为取决于CPU存储设置。

## 当前结果与验收

V2 MAIN为124张网络：原103张保留，新增模块调用104–106；ADD_I 107；CTU/CTD/CTUD 108–110；MOV_R 111；业务112–124。新模块SBR20、SBR21、SBR22。

已执行并通过：全部15种登记指令生成回读；原网络字节保留；改名未知数据可逆还原一致；容器长度；声明POU数；名称、符号登记、调用编号；ADD_I常量020401与VW区域；计数器输入续行；10个CLI负例（退出2、不发布工程、不输出裸堆栈）；对实际回读业务单元执行113次离线扫描解释，覆盖保持、停止优先、超时锁存/复位、持续故障优先、完成、次数及0/1/2状态。

离线扫描解释仅实现本业务涉及的子集，时间按测试tick推进，不能替代Siemens仿真/PLC。用户已明确确认 A1_NAMED_COMPLETE_V2.smart 官方编译成功，记录见 private/samples/A1_NAMED_COMPLETE_V2.verification.json。该确认覆盖当前V2整工程的官方编译，不覆盖PLC运行，也不自动覆盖以后修改配置生成的新工程。

## 扩展功能（2026-10-29）

新增内容：
- 13 种新指令和比较触点；
- I/Q/M 区地址，SM0.1 上电初始化；
- 启动沿（必须松开再按）；
- 自定义模块调用条件；
- 新增符号、改删 MAIN 网络；
- 5 个业务模板；
- 地址冲突检查；
- 离线模拟器 `smart_sim.py`。

配置写法、验证状态和限制见 [overview.md](overview.md) 的 smart_named 一节。示例配置为 `extended_features.json`，生成的 `samples/A1_NAMED_EXT_V2.smart` 已官方编译成功（V1 因 Q2.1 符号重复编译失败，已作废）。测试命令：

```bash
python -X utf8 tests/test_public.py
```

## 新功能（2026-10-29 第二批，已官方编译）

新增内容：
- 并联（OR）分支：`{"or": [...]}`，可嵌套；
- 下降沿 `N`、取反 `NOT`；
- 比较：六种运算 × 字节/INT/DINT/REAL，可用 B/I/D/R 后缀指定；
- 12 种新指令：INC_DW、DEC_W、DEC_DW、INV_W、MUL、DIV、WAND/WOR/WXOR（字、双字）；
- 定时器编号与类型、时基检查；
- `symbol_edits`：符号删除、改名、改地址、改注释；
- `edit_networks` 加 `pou`（改删子程序网络）和 `comment` 动作；
- 指令对象可写 `title`、`comment`。

暂不支持：中断、跳转、FOR、数据块/系统块。

## 第三批（2026-10-30，按 sample30/31做，已官方编译）

- 8 种新指令（单元取自用户样本 sample30.smart）：
  - `I_DI`（INT→DINT）、`DI_R`（DINT→REAL）、`ROUND`（四舍五入）、`TRUNC`（截断），写法 `IN`/`OUT`；
  - `SHL_W`、`SHR_W`（字左移/右移），写法 `IN`/`N`/`OUT`，`N` 为 0–255 常数或字节地址；
  - `SR`（置位优先）、`RS`（复位优先）：不用 `enable`，两个输入条件各写一个触点或串联数组（不支持并联）：
    `{"instruction":"SR","S1":"V3001.0","R":["V3001.1","V3001.2"],"OUT":"V3002.0"}`，RS 用 `S` 和 `R1`。
- 新顶层配置 `sbr_params`：给子程序加参数。
  - 每项 `{"pou":"SBR_0","name":"P_IN1","dir":"IN","type":"BOOL"}`；`dir` 为 IN / IN_OUT / OUT / TEMP，`type` 见第四批；可选 `before` / `after` 指定插在哪个同区参数前后，默认放在该区最后。
  - L 地址按 Micro/WIN 规则重排（BOOL 按位挨着排，INT 从下一个整字节开始）。
  - 用 sample30 → 31 验证：工具加同样 3 个参数后，变量表与 Micro/WIN 存的 sample31 逐字节一致。注意样本 31 里的 TESTIN1 实际落在 IN_OUT 区。
  - 子程序里已有程序时也可以在中间插参数，见第十一批。子程序已被调用时须写 `call_binding`，见第十批。
- 编译工程：`new_instructions_and_params.json` → `samples/A1_NAMED_INSTR_PARAM_V1.smart`，**用户确认官方编译成功**（2026-10-30）。源是 sample30，MAIN 末尾加 8 段新指令，SBR_0 加 5 个参数（IN BOOL、IN WORD、IN_OUT BOOL、OUT BOOL、OUT WORD；当时写作 INT，实际是 WORD，配置已改名）。

## 第四批（2026-10-30，按 sample32/33做，A1_NAMED_PARAM_CALL_V1 用户确认官方编译成功）

- `sbr_params` 支持更多类型、注释和 TEMP：
  - 可用组合（都有官方样本）：IN 为 BOOL、BYTE、WORD、INT、DWORD、DINT、REAL、STRING；IN_OUT、OUT、TEMP 都支持 BOOL、BYTE、WORD、INT、DWORD、DINT、REAL。STRING 只能做 IN（Micro/WIN 里 IN_OUT/OUT 设不成 STRING，会变成 DWORD）。其他组合会报错并列出可用的（新类型见第七批、第八批）。
  - 注意 WORD 和 INT 是两种类型（以前配置里写的 `INT` 实际是 WORD，已改名）。
  - 可选 `comment`（最多 79 字节）：`{"pou":"SBR_0","name":"P_INT","dir":"IN","type":"INT","before":"TESTIN","comment":"整数输入"}`。
  - 紧跟 EN 的 BOOL 输入是“能流输入”（Micro/WIN 画成连线），在它前面插入别的类型后，工具会像 Micro/WIN 一样自动取消它的能流标志。
  - 验证：从 sample31 加样本里的 9 个参数，变量表与 Micro/WIN 存的 sample33 逐字节一致；带注释时每个新行与 sample32 一致。
- 新指令 `CALL`：在 MAIN 末尾加一段调用子程序的网络（写在 `instructions` 里）：
  `{"instruction":"CALL","pou":"SBR_0","enable":"V3100.0","bindings":{"P_INT":"VW3114","P_REAL":2.5,"TESTOUT":"V3102.0", ...}}`
  - `bindings` 必须正好给出子程序的全部 IN / IN_OUT / OUT 参数（不含 EN 和 TEMP）。
  - 可绑地址或符号；IN 的 BYTE、WORD、INT、DWORD、DINT、REAL 还可以绑常数（BYTE/WORD/DWORD 见第九批）。IN_OUT 和 OUT 只能绑地址或符号。宽度不对会报错。
  - STRING 输入要绑 MAIN 的临时变量，写 `"#T_STR"`（`#` 可省）。这个临时变量是 DWORD，用顶层配置 `main_temps` 建：`[{"name":"T_STR","type":"DWORD"}]`。Micro/WIN 绑定后会把它的类型标记改成另一种 DWORD 写法，工具在同一配置里发现它绑了 STRING 输入，会自动这样写。其他类型见第六批。
  - `enable` 和其他指令一样，可以串联、并联。
  - 调用框格式取自 sample33：用 sample32 加 `main_temps` TESTstr 和同样绑定重建，MAIN 临时变量表和调用框单元都逐字节一致；排列规则与现有 47 个官方调用全部一致。
  - MAIN 临时变量的其他类型、能流输入见第五批、第六批。
- 编译工程：`param_types_and_calls.json` → `samples/A1_NAMED_PARAM_CALL_V1.smart`（**用户确认官方编译成功**，2026-10-30）。源是 sample31，SBR_0 加 14 个参数（7 种 IN 含 STRING、BYTE/WORD 的 IN_OUT 和 OUT、BOOL/INT/DWORD 的 TEMP，4 个带注释），MAIN 加临时变量 T_STR（DWORD），MAIN 末尾 2 段 CALL（P_STR 绑 #T_STR）（第 11 段全部绑地址；第 12 段 INT/DINT/REAL 绑常数，并联条件）。

写法见 [overview.md](overview.md) 的 smart_named 一节。示例配置 `new_features.json` 生成 `samples/A1_NAMED_NEXT_V1.smart`，用户已确认官方编译通过（2026-10-29）。测试命令：

```bash
python -X utf8 tests/test_public.py
```

## 第五批（2026-10-30，能流输入，按 sample32b和官方 MBUS_CTRL/MBUS_MSG 调用做，A1_NAMED_FLOW_CALL_V1 用户确认官方编译成功）

- `CALL` 支持有能流输入的子程序。能流输入（紧跟 EN 的 BOOL 输入）在 `bindings` 里写触点条件，不写地址：
  `{"instruction":"CALL","pou":"SBR_0","enable":["V3100.2","V3100.3"],"bindings":{"TESTIN":["V3100.4","!V3100.5","P"], ...}}`
  - 每个能流输入单独占一行，从左母线经触点连到调用框，和 EN 那一行一样。
  - 能流输入可以是一个触点或触点串联（可含常闭 `!`、P/N，但不能以 P/N 开头）；EN 和能流输入都可以并联，见第六批、第七批。
  - 验证：sample32b（Desktop 上改过的 sample32，已复制到 `samples/sample32b_power_flow_input.smart`）的调用段逐单元一致（只差空标签状态 0/1，以前编译过的工程也是这样）；调用框规则与现有 88 个调用全部一致，其中 19 个带能流输入（含官方 MBUS_CTRL、MBUS_MSG）。
- 编译工程：`power_flow_call.json` → `samples/A1_NAMED_FLOW_CALL_V1.smart`（**用户确认官方编译成功**，2026-10-30）。源是 sample31（SBR_0 的 TESTIN 是能流输入，后面还有 IN_OUT/OUT 参数），MAIN 第 11 段 EN、TESTIN 各接一个触点；第 12 段 EN 串联两个触点，TESTIN 串联常开、常闭和上升沿。

## 第六批（2026-10-30，按 sample32c做，A1_NAMED_PAR_TEMP_V1 用户确认官方编译成功）

- `CALL` 有能流输入时，EN 也可以并联，写法和其他指令一样：`"enable": {"or": ["V3200.0", "V3200.1"]}`，也可以串联、并联混用。
  - 并联占几行，调用框就在 EN 下面空出几行（空白续行），能流输入从并联下面那一行开始接。
  - 能流输入本身也可以并联，见第七批。
- `main_temps` 支持 BOOL、BYTE、WORD、INT、DWORD、DINT、REAL，可带 `comment`。绑 STRING 输入的临时变量写 DWORD 即可（见第四批）。
  - 地址和 Micro/WIN 一样自动排：BOOL 按位排，其他类型从下一个整字节开始。例如样本里依次是 L0.0、LB1、LW2、LW4、LD6、LD10、LD14。
  - 先填空行，空行用完后接着往后加，和 Micro/WIN 一样不再留空行。总共不能超过 L 区 64 字节。
  - 绑 STRING 输入的临时变量写 `DWORD`（第七批起；旧写法 `STRING` 仍然可用，效果一样）。`param_types_and_calls.json` 已改回 `DWORD`，重新生成的文件和已编译的 A1_NAMED_PARAM_CALL_V1 逐字节一致。
- 验证：用工具从 sample32b 重建 sample32c（Desktop 上的 sample32，已复制到 `samples/sample32c_parallel_and_temp.smart`）。MAIN 临时变量表逐字节一致；EN 并联的调用段逐单元一致（只差空标签状态 0/1）。
- 编译工程：`parallel_flow_and_temp.json` → `samples/A1_NAMED_PAR_TEMP_V1.smart`（**用户确认官方编译成功**，2026-10-30）。源是 sample31。
  - MAIN 加 7 个临时变量（BOOL 到 REAL 各一个，3 个带注释）。
  - 第 11 段：EN 两路并联，TESTIN 接一个触点。
  - 第 12 段：EN 先串一个触点再接三路并联（其中一路是常开串常闭），TESTIN 串联常开和常闭。
  - 两段后面都还有 IN_OUT/OUT 参数（样本里没有这种组合，已由这次编译确认）。

## 第七批（2026-10-30，按 sample32d做，A1_NAMED_PARAM_TYPES2_V1 用户确认官方编译成功）

- 子程序参数新增类型：IN_OUT 支持 INT、DWORD、DINT、REAL；OUT 支持 DINT、REAL。
  - 验证：工具从 sample32c 加同样的参数，SBR_0 每一行参数都和 Micro/WIN 存的 sample32d（Desktop 上的 sample32，已复制到 `samples/sample32d_param_types.smart`）逐字节一致。
  - OUT INT/DWORD 和 TEMP BYTE/WORD/DINT/REAL 见第八批。
- 能流输入可以并联，写法和 EN 一样：`"TESTIN": {"or": ["V3300.1", "V3300.2"]}`，也可以串联、并联混用。
  - EN 和每个能流输入各占一组行，组的第一行连到调用框。上面一组占几行，调用框就空出几行，下一个能流输入从下一行开始。
  - 最后一个能流输入多占的行，和调用框下面的参数行共用，不再空行。
- MAIN 临时变量可以直接绑到任何类型相同的参数上，写 `"#T_R"`。类型不同或没有这个变量会报错。
  - 例如 REAL 临时变量可以绑 IN_OUT REAL 和 OUT REAL。
- 验证：sample32d 第 9 段（EN、test、test3 各两路并联，IO4/OU4 绑 #test8）重建后逐单元一致（只差空标签状态 0/1）。
- 编译工程：`param_types_more.json` → `samples/A1_NAMED_PARAM_TYPES2_V1.smart`（**用户确认官方编译成功**，2026-10-30）。源是 sample31。
  - SBR_0 加 TESTIN2（第二个能流输入），以及 IO_INT、IO_DW、IO_DI、IO_R（IN_OUT）、OUT_DI、OUT_R（OUT）。
  - MAIN 加临时变量 T_INT、T_DW、T_DI、T_R。
  - 第 11 段：TESTIN 两路并联，TESTIN2 是“常开”并联“常开串常闭”；新参数全部绑 MAIN 临时变量。
  - 第 12 段：EN 两路并联，TESTIN2 三路并联；新参数绑 V 区。
- DWORD 有两种存法：普通的（类型标记 `90 00`）和 Micro/WIN 绑定 STRING 输入后改成的（`10 00`）。用户确认后者也是 DWORD（样本 32d 的 TEMP OU5、样本 33 的 #TESTstr）。
  - 工具读取时两种都识别为 DWORD。新建时按普通存法写，只有在同一配置里绑了 STRING 输入的 MAIN 临时变量才用 `10 00`。
  - 源工程里已有的普通 DWORD 临时变量不能直接绑 STRING 输入（没有样本），会报错，提示在 main_temps 里新建。

## 第八批（2026-10-30，按 sample32e做，A1_NAMED_PARAM_TYPES3_V1 用户确认官方编译成功）

- 子程序参数新增：OUT 支持 INT、DWORD；TEMP 支持 BYTE、WORD、DINT、REAL。参数类型组合到此齐全（STRING 只能做 IN）。
  - 验证：工具从 sample32d 加同样的参数，SBR_0 每一行都和 sample32e（Desktop 上的 sample32，已复制到 `samples/sample32e_param_types2.smart`）一致。
  - 只有 OU8、OU5 各差 1 个字节，是 DWORD 的两种存法：OU8 是设成 STRING 后变成的 DWORD（`10 00`），OU5 是从这种存法改回的普通 DWORD（`90 00`）。工具新建一律用普通存法。
- 调用框：OUT 参数比左侧（IN/IN_OUT）多时，多出的 OUT 名字放在该格的第一个位置（样本 32e 的 OU8），工具已照做。样本第 9 段重建后逐单元一致。
- 编译工程：`param_types_more2.json` → `samples/A1_NAMED_PARAM_TYPES3_V1.smart`（**用户确认官方编译成功**，2026-10-30）。源是 sample31。
  - SBR_0 加 OUT_INT（OUT INT）、OUT_DW、OUT_DW2（OUT DWORD），以及 TMP_B、TMP_W、TMP_DI、TMP_R（TEMP）。
  - MAIN 加临时变量 T_INT、T_DW。
  - 第 11 段：新 OUT 参数绑 V 区；OUT 共 5 个，比左侧 3 个多，最后一行两个 OUT 都在格子的第一个位置。
  - 第 12 段：EN 和 TESTIN 并联，OUT_INT、OUT_DW 绑 MAIN 临时变量。

## 第九批（2026-10-30，常数实参，按官方 MBUS_CTRL/MBUS_MSG 调用做，A1_NAMED_CALL_CONST_V1 已官方编译）

- `CALL` 的 BYTE、WORD、DWORD 输入现在可以绑常数（只限 IN；IN_OUT/OUT 仍须地址）。写整数：`"P_DWORD": 9600`。
  - 写法和 Micro/WIN 一样：按数值大小选最小宽度（0–1、2–255、256–65535 各一种）。官方 MBUS 调用里 Port=0、Slave=1、Parity=2、Timeout=1000、Baud=9600、Addr=40100 都是这样存的，工具生成的操作数和它们逐字节一致。
  - 范围：BYTE 0–255，WORD 0–65535，DWORD 0–4294967295；负数或超范围报错。
  - DWORD 大于 65535 的常数按同样规律写（第四种宽度），A1_NAMED_CALL_CONST_V1 里的 100000 已官方编译通过（2026-10-31）。
- CALL、`main_temps` 和临时变量实参的操作数已多次官方编译，不再列在 `needs_official_compile` 里。
- 编译工程：`constant_actuals.json` → `samples/A1_NAMED_CALL_CONST_V1.smart`（**已官方编译**，2026-10-31）。源是已编译的 A1_NAMED_PARAM_CALL_V1。
  - 第 13 段：P_BYTE=2、P_WORD=1000、P_DWORD=9600（和官方写法相同），以及 INT、DINT、REAL 常数。
  - 第 14 段：边界值 P_BYTE=1、P_WORD=65535、P_DWORD=100000（大于 65535），以及负的 INT、DINT、REAL。

## 第十批（2026-10-31，给已被调用的子程序加参数，按 sample32f/32g做，A1_NAMED_CALL_UPDATE_V1 已官方编译）

- 样本结论：
  - 在 Micro/WIN 里给已被调用的子程序加参数，它**不会**改 MAIN 里的调用框，编译报"该POU包含一个或多个对参数化子例程无效引用"（sample32f）。
  - 用户手动补好引脚后（sample32g），那段调用和工具从头生成的完全一致。
- `sbr_params` 现在可以给已被调用的子程序加参数，工具会把所有已有调用一起补上新引脚。新参数怎么接线：
  - `"call_binding": 值`：所有已有调用都用这个值；
  - `"call_bindings": {"MAIN:12": 值}`：按调用分别给，键是"所在块:网络号"（子程序里的调用写子程序名，如 `"SBR_1:2"`），优先于 `call_binding`。
  - 值的写法和 CALL 的 bindings 一样：能流输入写触点条件（可串联、并联），其他写地址、符号、常数或 `#临时变量`（只限 MAIN 里的调用）。
  - 例：`{"pou":"SBR_0","name":"P_W","dir":"IN","type":"WORD","call_binding":1000,"call_bindings":{"MAIN:12":"VW3610"}}`
  - TEMP 不在调用框上，不用写；子程序没被调用时写了会报错；漏给某个调用也会报错，并列出所有调用的位置。
- 怎么补：
  - 已有调用里 EN 和各能流输入的触点原样保留，各引脚原来的实参原样保留，只加新引脚，标题和注释不变。
  - 调用框留在原来那一列（触点到框之间的导线长度不变，原来没有导线也不加）。
  - 改写前先检查：把这段调用按原样重建一遍，必须和原来一致（只允许空标签状态、引脚行编号字节这两处 Micro/WIN 本身就有两种写法的差别）。重建不一致、调用框已失效、或者框右边还有别的元件，就拒绝，提示在 Micro/WIN 里手动改。
  - 检查范围：官方样本、用户样本和samples里 1177 段有效调用，拆开重建全部一致（样本32f 那段失效的调用被正确拒绝）。
  - 不能同时在 `edit_networks` 里删除或替换要补引脚的那段调用。
- 生成报告里 `calls_updated` 列出改了哪些调用、加了什么。这项功能已官方编译确认，不再列在 `needs_official_compile` 里。
- 编译工程：`add_param_to_called_sbr.json` → `samples/A1_NAMED_CALL_UPDATE_V1.smart`（**已官方编译**，2026-10-31）。源是已编译的 A1_NAMED_PARAM_TYPES2_V1，SBR_0 已被 MAIN 第 11、12 段调用。
  - 加 TESTIN3（第三个能流输入）：第 11 段接 V3600.0，第 12 段接 V3600.1 并联 V3600.2。
  - 加 P_W（IN WORD）：第 11 段常数 1000，第 12 段 VW3610。
  - 加 IO_W（IN_OUT WORD）：两段都接 VW3602。
  - 加 OUT_W（OUT WORD）：第 11 段 VW3604，第 12 段 VW3606。
  - 加 T_X（TEMP INT）。

## 第十一批（2026-10-31，子程序已有程序时在中间插参数，按 sample32i/32j做，A1_NAMED_PARAM_MOVE_V1 已于 2026-10-31 官方编译通过）

- 样本结论：子程序里的指令引用参数时存的是**参数名**（`#test3`、`#IO1`、`#OU6`），不是 L 地址。在 Micro/WIN 里中间插参数后，这些指令一个字节都没变。所以插参数只要改变量表里的地址，不用改指令。
- `sbr_params` 现在不再因为"插入会移动 L 地址且子程序里已有程序"而拒绝。生成报告中，每个参数的 `moved` 列出地址被移动的参数；如果子程序里有程序，还会标 `code_untouched: true`。
- 仍然拒绝的情况：子程序里有工具认不出的直接地址操作数（可能是直接写的 L 区地址，比如 `LW10`），因为这种指令不会跟着参数名走。
- 和 Micro/WIN 对比：从 32i 用工具插入 test_新（IN BOOL，放在 test3 前）和 OU新（OUT BOOL，放在 OU3 后，地址 L30.0），变量表到 OU7 为止和 32j 逐字节一致，SBR_0 指令不变。
  - OU8 以后不同：Micro/WIN 把 OU8 存成 LD37，和 OU7 重叠，后面的 TEMP 也跟着少了 4 字节。这看起来是 Micro/WIN 的问题。工具按正常规则排：OU8 在 LD41，OU5 在 LD45……
- 已知限制：BOOL 参数的地址用一个字节存位号，最多到 L31.7。插入后如果有 BOOL 被挤到 L32.0 以后，工具会报"L地址超出范围"。
- 编译工程：`insert_param_with_code.json` → `samples/A1_NAMED_PARAM_MOVE_V1.smart`（2026-10-31 官方编译通过）。源是样本32i（SBR_0 里有 `#test3` 触点和 `MOV_W #IO1 → #OU6`，被 MAIN 第 9 段调用）。
  - 加 test_新（IN BOOL，放在 test3 前，调用接 CPU_输入0）
  - 加 OU新（OUT BOOL，放在 OU3 后，L30.0，调用接 V200.0）
  - 加 OU_W新（OUT WORD，放在 OU6 前，LW35，调用接 VW210）：OU6 从 LW34 移到 LW37
  - 编译后请看：能否编译通过；SBR_0 变量表的地址列，OU6 应为 LW37、OU8 应为 LD43、temp4 应为 LD58。

## 第十二批（2026-10-31，在子程序里调用另一个子程序，按 sample32k做，A1_NAMED_SBR_CALL_V1 已于 2026-10-31 官方编译通过）

- 样本结论（sample32k：SBR_0 第 3 段调用 SBR_1，EN 接 SM0.0，SBR_1 的 IO1 接 SBR_0 自己的参数 `#test`）：
  - 子程序里的调用框和 MAIN 里的完全相同。
  - 实参 `#test` 和 MAIN 临时变量的存法一样，都是按名字存的。
- 用法：用 `edit_networks` 的 `replace`，写上 `"pou": "SBR_0"`，把子程序里的某个网络（通常是空网络）换成 CALL：
  - `{"pou":"SBR_0","network":4,"action":"replace","instruction":{"instruction":"CALL","pou":"SBR_1","enable":"V300.0","bindings":{"IO1":"#test3"}}}`
  - `"#名字"` 在子程序里的调用中，指这个子程序自己的参数或 TEMP，类型必须一致。也可以绑全局地址、符号、常数，和 MAIN 里一样。
  - 拒绝的情况：子程序调用它自己；`#名字` 找不到；类型不一致；STRING 输入（目前只支持在 MAIN 里绑 MAIN 临时变量）。
- 对比：工具写的调用框和 Micro/WIN 的逐字节一致。触点前的写法有两处不同，两种都合法：
  - Micro/WIN 把 SM0.0 存成地址，工具用它的符号名 Always_On；
  - Micro/WIN 把调用框紧贴触点，工具中间画一段导线。
  - Micro/WIN 写的这段调用，工具能原样拆开再重建。
- 还不支持：普通指令里用 `#参数`（比如触点 `#test3`），（新建子程序见第二十七批）。
- 编译工程：`nested_subroutine_call.json` → `samples/A1_NAMED_SBR_CALL_V1.smart`（2026-10-31 官方编译通过），源是样本32k：
  - SBR_0 第 4 段：调用 SBR_1，EN 接 V300.0，IO1 接 `#test3`；
  - SBR_0 第 5 段：调用 SBR_1，EN 为 V300.1 并联 V300.2，IO1 接 V300.3。

## 第十三批（2026-10-31，MAIN 临时变量接 STRING 输入，按 sample32l/32m和用户说明，A1_NAMED_STR_DWORD_V1 已官方编译）

- 结论（用户确认）：
  - MAIN 的临时变量不能是 STRING 类型。在 MAIN 里建 STRING 临时变量时，Micro/WIN 会自动改成 DWORD，存法是类型块 `10`（普通 DWORD 是 `90`）。
  - 子程序的接口可以是 STRING，MAIN 的 DWORD 临时变量可以接到 STRING 接口上。
- 样本32l→32m：str1 在绑定前已经是 `10` 存法，绑定后这一行没变。工具写出的调用和 Micro/WIN 一致，只差 SM0.0 写成符号 Always_On。
- 工具改动：已有的**普通 DWORD 临时变量**（`90` 存法）也可以绑 STRING 输入，不再报错要求新建，这一行也保持不变。
  - 在同一配置里用 `main_temps` 新建、又绑到 STRING 输入的变量，仍按 `10` 存法写，和以前一样。
- 编译工程（分两步，因为要先有一个普通 DWORD）：
  - `dword_temp.json` → `samples/A1_NAMED_STR_DWORD_BASE.smart`：从样本32l 加 MAIN 临时变量 dw2（普通 DWORD，LD4）。
  - `dword_temp_string.json` → `samples/A1_NAMED_STR_DWORD_V1.smart`（2026-10-31 官方编译通过）：MAIN 第 9 段调用 SBR_1，EN 接 V300.0，STR1 接 `#dw2`。

## 第十四批（2026-10-31，计数器、SR/RS 的输入用并联，按 sample32n/32o，A1_NAMED_BOX_OR_V1 已官方编译）

- 写法：
  - SR 的 `S1`/`R`、RS 的 `S`/`R1` 现在除了触点或串联数组，也可以写并联 `{"or": [...]}`（和 enable 的写法一样，可以嵌套）。
  - 计数器不写 `enable` 时，`CU`/`R`（CTU）、`CD`/`LD`（CTD）、`CU`/`CD`/`R`（CTUD）各是一个完整的输入行，也可以写串联或并联。例：`{"instruction":"CTU","C":"C10","PV":10,"CU":{"or":["V400.0","V400.1"]},"R":"V400.2"}`。
  - 写了 `enable` 的计数器还按旧写法：enable 加在每个输入前面，每个输入只能是一个触点，不能并联。
- Micro/WIN 的画法（样本32o）：
  - 并联的输入占几行，指令框就在这个输入的引脚下面插几行空白框行，后面的引脚和 PV 行一起往下移。
  - 空白框行是框里普通引脚行的副本，清掉引脚名，类型改成续行。
  - 每个输入行的触点后面补导线，框前面统一有一根导线。
- 核对：样本32n 加 4 条指令（CTU、SR、CTD、RS，各一个输入并联），生成结果和样本32o 逐个单元一致。只有 SR/RS 的输出不一样：样本里接了线圈，工具仍然画成原来的箭头（已编译过的写法）。
- 编译工程：`counter_sr_parallel.json` → `samples/A1_NAMED_BOX_OR_V1.smart`（2026-10-31 官方编译通过），MAIN 第 2–9 段：
  - 2–5 段：和样本32o 一样的 CTU、SR、CTD、RS；
  - 6 段：CTU 的 R 并联，CU 是串联加常闭；
  - 7 段：SR 的 S1 三路并联（其中一路是串联），R 也并联；
  - 8 段：CTUD 的 CD 并联；
  - 9 段：CTU 不写 enable、输入都是单触点。
  - 6–9 段的画法样本里没有，是按同一规则推出来的，已随本工程编译通过。

## 第十五批（2026-10-31，十六进制常数，按 sample32p/32q，A1_NAMED_HEX_V1 已官方编译）

- 样本结论：Micro/WIN 给十六进制常数单独存了标记。数值字节和十进制一样，只是操作数类型码的第一个字节是 `04`（十进制是 `01`，工具写的有符号整数是 `02`）。中间字节是引脚宽度：MOV_B `16#FF` → `040201`，MOV_W `16#1234` → `040401`，MOV_DW `16#12345678` → `040801`。工具写出的这 3 个操作数和样本逐字节一致。
- 写法：凡是能写整数常数的地方，都可以写字符串 `"16#FF"`（1–8 位十六进制，不分大小写）：
  - INT 输入（MOV_W、ADD_I 等的 IN/IN1，可到 16#FFFF）；
  - DINT 输入（*_DI 的 IN1，可到 16#FFFFFFFF）；
  - 定时器 PT、计数器 PV（到 16#7FFF）；
  - SHL/SHR 的 N、BLKMOV_W 的 N；
  - CALL 的 BYTE/WORD/DWORD 常数实参；
  - 比较触点的右侧，如 `"VW502 > 16#FF"`（INT 的 `>`/`<` 同样改写成 `>=`/`<=`）。
- 新增：MOV_B 和 MOV_DW 的 IN 现在也能写常数（十进制或十六进制）。以前只能写地址。
- 不能写十六进制的地方会报错：REAL 输入、输出参数、超出范围的值。
- 十六进制常数的宽度按引脚类型写（字 → `04`，双字 → `08`），不按数值大小；小数值 16#5 和 16#FFFF、16#FFFFFFFF 都已随 A1_NAMED_HEX_V1 编译通过。
- 编译工程：`hex_constants.json` → `samples/A1_NAMED_HEX_V1.smart`，MAIN 第 1–11 段（2026-10-31 官方编译通过；第一次编译报错，原因见下面的 SM0.0，用户补回系统符号表后编译通过，这个文件现在就是补过符号表的版本）：
  - 1–3 段：和样本32q 一样；
  - 4 段：MOV_W 16#FFFF；5 段：MOV_W 16#5；6 段：MOV_DW 16#FFFFFFFF；
  - 7 段：MOV_DW 十进制 100；
  - 8 段：比较触点 VW502 > 16#FF；
  - 9 段：ADD_I IN1=16#10；
  - 10 段：MOV_B 十进制 7；
  - 11 段：CTU PV=16#20。
- SM0.0 和系统符号表（A1_NAMED_HEX_V1 第一次编译报错的原因）：
  - sample32 的系统符号表被删掉了，工程里没有 Always_On 这个符号。工具以前总把 SM0.0 写成 Always_On，Micro/WIN 找不到这个符号就报错。
  - 现在工具先查工程的符号表：SM0.0 有符号就用符号（Always_On 和以前完全一样）；没有就直接写 SM0.0 地址，和 Micro/WIN 自己在样本32q 里的写法相同。
  - 模块调用不写 enable 时会套用模板里的 Always_On；工程没有这个符号时，改成按 `enable: "SM0.0"` 画。
  - 其他 SM 地址（SM0.1、SM0.5 等）仍然要求工程里有符号，没有就报错。
  - 确认用工程：同一个配置现在输出 `samples/A1_NAMED_HEX_V2.smart`（2026-10-31 不补符号表直接官方编译通过）。内容和 V1 相同，只是 SM0.0 写成地址；源工程32p 没有系统符号表，不要补符号表，直接编译。

## 第十六批（2026-10-31，删除子程序，按 sample33/33 (1)，两个编译工程已于 2026-10-31 编译通过）

- 样本：`sample33.smart`（MAIN、SBR_0、SBR_1）在 Micro/WIN 里删掉 SBR_1 另存为 `sample33 (1).smart`，已复制为 `samples/sample33r_delete_sbr_before.smart` 和 `samples/sample33s_delete_sbr_after.smart`。
- 样本结论：Micro/WIN 删除子程序只改 4 处：
  - 整个程序块去掉；
  - MAIN 前面的程序块计数减 1；
  - POU 符号表里这个子程序的那一条去掉，表的条数减 1；
  - 后面各条开头的序号依次减 1。

  其余字节不变（另存时文件名和保存时间会变，这两样工具不改）。工具从 33r 删 SBR_1 的结果和 33s 除这两样外逐字节一致。
- 写法：顶层加 `"delete_pous": ["子程序名", ...]`。
- 执行顺序：在改删网络之后、追加模块和指令之前。所以同一份配置里可以先用 `edit_networks` 删掉调用它的网络，再删子程序：
  ```json
  {"edit_networks": [{"network": 106, "action": "delete"}], "delete_pous": ["动作累计模块"]}
  ```
- 会被拒绝的情况：
  - 还有调用（报出是哪个程序块的哪一段）；
  - MAIN 和中断程序；
  - Modbus 这类库程序块；
  - 没在 POU 符号表登记的子程序；
  - 名字不存在或重复；
  - 同一份配置里还在 edit_networks、sbr_params、modules 或 CALL 里用到要删的子程序。
- 已由样本证明（不用再编译）：删的是最后一个程序块、编号又最大的子程序。
- 下面两种情况已由编译工程确认（2026-10-31 编译通过），审计里会记录但不再要求编译：
  - `delete_pou_not_last`：后面还有别的程序块。一般工程里中断程序 INT_0 排在最后，删任何子程序都属于这种。
  - `delete_pou_gap`：删掉的子程序编号比剩下的某个子程序小，编号会留空。
- 编译工程（都从 A1_NAMED_COMPLETE_V2 生成）：
  - `delete_subroutine.json` → `samples/A1_NAMED_DEL_SBR_V1.smart`：删 MAIN 第 106 段（调用）和子程序 `动作累计模块`（编号 22，最大；后面有 INT_0）。
  - `delete_subroutine_gap.json` → `samples/A1_NAMED_DEL_SBR_GAP_V1.smart`：删 MAIN 第 104 段（调用）和子程序 `泵`（编号 20；编号 21、22 的子程序还在）。

## 第十七批（2026-11-01，给工程加 Modbus 库，按 sample35/35 (1)，两个编译工程已于 2026-11-01 编译通过）

- 样本：`sample35.smart`（新建空工程）拖入 MBUS_CTRL、MBUS_MSG，库存储区分配 VB4000，另存为 `sample35 (1).smart`。已复制为 `samples/sample35a_new_empty.smart` 和 `samples/sample35b_modbus_library.smart`。
- 补充：Micro/WIN 删掉库指令的调用后，库程序块仍留在工程里（样本34 (1) 就是这种情况）。
- 样本结论：加库共改 5 处，其余字节不变：
  - MAIN 前面的程序块计数加 4；
  - 4 个库程序块：MBUS_CTRL、MBUS_MSG、MBUSM1 是子程序，排在已有子程序后面，编号接着排；MBUSM2 是中断程序，排在已有中断程序后面；
  - POU 符号表在第一个非子程序条目前加 MBUS_CTRL、MBUS_MSG 两条，后面各条序号加 2；
  - 符号表计数加 1；
  - 最后一张符号表后面加库符号表 "Modbus RTU Master (v2.0)"，里面是库存储区起点、27 个库变量地址和 MBUSM1/MBUSM2 的编号。
- 工具结果：从 35a 加库（VB4000），MAIN 之后的所有字节和 35b 完全一致，文件头只差工程名和保存时间。把库符号表换算到另一个已有库的工程的地址（VB348）和编号（16~18、中断 1），得到的也和那个工程逐字节相同。
- 库程序块按样本原样搬入：块里的缓存地址 Micro/WIN 编译时会按库符号表重算（35b 里就是缓存 VB2000、表里 VB4000），所以换起点只改库符号表。
- 写法：
  ```json
  {"add_library": {"name": "modbus_rtu_master", "base": "VB4000"},
   "instructions": [
     {"instruction": "CALL", "pou": "MBUS_CTRL", "enable": "SM0.0", "bindings": {"Mode": "SM0.0", "Baud": 9600, "Parity": 2, "Port": 0, "Timeout": 1000, "Done": "V3100.0", "Error": "VB3101"}},
     {"instruction": "CALL", "pou": "MBUS_MSG", "enable": "V3100.0", "bindings": {"First": "V3102.0", "Slave": 1, "RW": 0, "Addr": 40001, "Count": 10, "DataPtr": "&VB3200", "Done": "V3102.1", "Error": "VB3103"}}]}
  ```
  - 加库最先执行，所以同一份配置里后面的指令、改网络都能直接调用 MBUS_CTRL/MBUS_MSG。
  - 库存储区占 286 字节（VB4000~VB4285）。
- 新增取地址写法 `&VB3200`：只能用于 DWORD 参数，比如 MBUS_MSG 的 DataPtr。格式和一个已编译工程里 Micro/WIN 写的 `&VB210` 相同。
- 会被拒绝的情况：
  - 工程里已经有 Modbus 库；
  - 库存储区和工程已用的地址或符号重叠；
  - 新指令往库存储区里写；
  - base 不是 VB 地址，或者超出 V 区；
  - 已有 mModbus 开头的同名符号；
  - 程序块顺序不是"MAIN、子程序、中断程序"。
- 已由样本证明（不用再编译）：只有 MAIN 的新工程，库放在 VB4000。
- 已由编译工程确认（2026-11-01 编译通过）：`modbus_library_after_sbr`（工程里已有子程序）、`modbus_library_base_moved`（起点不是 VB4000）。
- 工程里已有中断程序（`modbus_library_after_int`）：第三十一批的 `add_modbus_library_hw_b` 已于 2026-11-02 编译通过。
- 编译工程：
  - `add_modbus_library.json` → `samples/NEW_MODBUS_LIB_V1.smart`：从 35a 生成，VB4000，两个调用。用来端到端确认：新工程加库再加调用，能编译通过。
  - `add_modbus_library_existing_sbr.json` → `samples/NEW_MODBUS_LIB_SBR_V1.smart`：从 33r（SBR_0、SBR_1）生成，VB2000，调用同上。库子程序编号 2~4。

## 第十八批（2026-11-01，换 CPU、加减扩展模块，按 7 个硬件样本做，两个编译工程已于 2026-11-01 编译通过）

- 样本：桌面 7 个工程已复制到 `samples/hw_A_ST40.smart` … `hw_G_SR60_6modules.smart`。共 4 种 CPU（ST40、SR30、SR40、SR60），18 种模块：
  - 数字量：DE08、DE16、DR08、DT08、QT16、QR16、DT16、DT32、DR32
  - 模拟量：AE04、AE08、AQ02、AQ04、AM03、AM06、AR02、AR04、AT04
- 样本结论：改硬件只动 5 处，其余字节不变：
  - CPU 记录：型号、固件、输入点数和每点滤波；
  - CPU 参数块：以 "CPU SR60" 这类名字开头；
  - 系统符号表里约 48 个字节型符号的标志位：ST40 是 04，SR 系列是 14；
  - 扩展模块槽位表：6 个槽，模块记录长短不一，空槽 8 个 0；
  - I/O 符号表：顺序是 AI、AQ、I、Q，地址按槽位推算：EMk 数字量从 IB/QB(8+4k) 起，模拟量从 AIW/AQW(16+16k) 起。
- 工具结果：样本之间互相改出 9 种组合，全部和 Micro/WIN 保存的一样（只差工程名和保存时间）。组合包括 ST40→SR60、SR60→SR30/SR40、加模块、换模块、SR30→ST40 并删光模块。
- 写法：
  ```json
  {"hardware": {"cpu": "SR40", "modules": ["DE16", "DE16", "DR08", "AE04"]}}
  ```
  - `cpu`、`modules` 都可省略，省略就是不变。
  - `modules` 从 EM0 起排列，最多 6 个，`null` 表示空槽。
  - 改硬件最先执行，后面的加库、指令等照常。
- 保留的东西：
  - 某个槽位的模块没变，就保留它原来的记录（包括模拟量量程等设置）；
  - I/O 符号的地址还在，就保留原行（改过的名字、注释）。模板里一个改过名的 I/O 符号就是这样保留下来的（公开的 sample30 里是 `WATCH01_____________`）。
- 会被拒绝的情况：
  - 不认识的 CPU 或模块名（目前只有上面这些样本）；
  - 模块中间留空槽；
  - 和现有硬件一样；
  - 新硬件少了程序或符号表在用的 I/Q 地址。只查过程映像区字节 0~31；设 `address_check: warn` 可以放行，审计里会列出来；
  - 带 PROFINET IDevice 的工程换成 SR30、SR40、SR60、ST60 以外的 CPU，或 PN 配置还没点过“生成”（见第十九批）。
- 审计里的提醒：
  - 换 CPU 后，CPU 输入滤波等参数恢复为样本默认值；
  - 换成 SR 系列后不能用高速脉冲输出；
  - 新加的模拟量模块是默认量程；
  - AIW/AQW 地址没有检查。
- 已由编译工程确认（2026-11-01 编译通过）：`hardware_cpu`（换 CPU）、`hardware_modules`（加减模块）、`hardware_pn_project`（带 PN 的工程加模块）。审计里不再标出。
- 编译工程：
  - `add_modules.json` → `samples/NEW_HW_MOD_V1.smart`：在带 PN 的模板（SR60 + DE16、DE16、DR08）上加 EM3 AE04、EM4 DT16。I/O 符号从 100 行增至 120 行，改过名的 I/O 符号保留。
  - `change_cpu.json` → `samples/NEW_HW_CPU_V1.smart`：从硬件样本 D（SR60 + DE16、DE16、DR08）改成 ST40 + DE16、DR08、AE04、AQ04。EM0 保留原记录，其余来自样本。
- 编译时请在系统块里看一眼：CPU 型号、各槽模块、I/O 地址是否和上面一致。

## 第十九批（2026-11-01，带 PROFINET IDevice 的工程换 CPU，按 5 个 PN 样本做，2026-11-01 编译通过）

- 样本：sample30（SR60，带 PN）在 Micro/WIN 里换成 SR40，分别是“没在 PN 设置里点生成”“点了生成”“改 PN 名称再生成”“改 PN 名称和传送长度再生成”。
- 换 CPU 后，Micro/WIN 在 PN 配置里改了三处：
  - PN 配置块里的 CPU 名称和说明文字（如“CPU SR40”“PLC 200 SMART CPU SR40(AC/DC/Relay); 用户程序大小…”）；
  - PN 配置块里再记一次的 CPU 型号编号；
  - `PROFINET IDevice` 符号表里的标志位（sample30 里是 14，点过“生成”后是 04）。后来的改 IP 样本说明：SR60 点“生成”后也是 04，这一位表示“刚生成过”，跟 CPU 型号无关。
- 只换 CPU 不点“生成”时，这三处都还是旧 CPU 的（说明文字整个缺失）。工具遇到这种工程会拒绝，请先在 Micro/WIN 的 PN 设置里点“生成”并保存。
- 工具做法：CPU 记录、CPU 参数块、PN 里的说明文字、型号编号和标志位都取自对应的 PN 样本。PN 设备名、传送区长度等设置不动。
  - 换成 SR40 的样本：`samples/hw_PN_SR40_generated.smart`；换成 SR60 的样本：`samples/pn_ip.smart`（第二十一批收到，比 sample30 更接近点过“生成”的状态：CPU 参数块的固件版本是 V02.05，和 PN 说明里的“SR60 B2”一致，标志位 04）。
  - 所以带 PN 的工程目前只能换成 SR40 或 SR60（第二十四批起加了 SR30、ST60）。
- 验证：sample30 用工具换成 SR40，与 Micro/WIN 点了“生成”的样本逐字节一致；反过来 SR40 换回 SR60 也与 sample30 一致（工程名和保存时间除外）。
- 改 PN 名称、改传送长度两个样本说明：这些改动只在 PN 配置块内部，和换 CPU 互不影响。工具暂不支持改 PN 名称或传送长度。
- 编译工程（2026-11-01 编译通过）：`pn_change_cpu.json` → `samples/NEW_HW_PN_CPU_V1.smart`：带 PN 的模板从 SR60 换成 SR40，模块不变。
  - SR40 只有 24 个输入（IB0~IB2）。模板程序里有 3 段用到 IW2（IB2~IB3），IB3 在 SR40 上没有，所以配置里设了 `address_check: warn`。这几处能编译，但实机上 IB3 读不到输入。
  - 审计会标出 `hardware_pn_cpu`，编译通过后再去掉。
- 编译时请看一眼：系统块 CPU 是 SR40；PROFINET 设置里设备名和传送区和原来一样；编译无报错。

## 第二十批（2026-11-01，改 PROFINET 设备名，按“改 PN 名称再生成”样本做，2026-11-01 编译通过）

- 配置：顶层加 `"profinet": {"name": "plc200a1"}`。可以和 `hardware` 一起用（先改硬件，再改名）。
- 样本：在 SR40 的 PN 样本上把设备名 plc200b2 改成 plc200a1，点“生成”后保存。Micro/WIN 只改了两处，没有校验和，PN 符号表也不变：
  - 系统块以太网口设置：IP、子网掩码、网关后面的设备名字段（定长，名称后补 0）；
  - PN 配置块：2 字节名称长度 + 名称，后面是同一组 IP、子网掩码、网关。
- 验证：工具改名结果与样本逐字节一致；改回去也与原样本一致。
- 名称规则：1~63 个小写字母、数字、“-”或“.”，首尾必须是字母或数字，不能全是数字。
- 样本里新旧名称一样长（8 个字符）。名称变长或变短是按结构推出来的，已由 NEW_PN_NAME_V1（名称变长 4 个字符）编译确认。
- 会被拒绝：工程没有 PROFINET IDevice 配置；名称不合规；名称和现在一样；PN 配置块里找不到这个名称（比如还没点过“生成”）。
- 只改名时 IP 等设置不变（改 IP 见第二十一批），传送区不改。改了名以后，PN 控制器那边（如 S7-1200/1500 的 TIA 工程）的设备名也要改成一样。
- 编译工程（2026-11-01 编译通过）：`pn_rename.json` → `samples/NEW_PN_NAME_V1.smart`：模板的设备名从 plc200b2 改成 plc200-line2（变长了 4 个字符）。`profinet_name` 已确认，审计里不再标出。
- 编译时请看一眼：系统块以太网端口里的设备名，和 PROFINET 向导里的设备名，都是 plc200-line2；IP 还是 192.168.41.18；编译无报错。

## 第二十一批（2026-11-01，改 PROFINET 的 IP 地址、子网掩码、网关，按 2 个样本做，2026-11-01 编译通过）

- 配置：`"profinet": {"ip": "192.168.2.50", "subnet_mask": "255.255.255.0", "gateway": "192.168.2.1"}`，可以和 `name` 写在一起，每项都可省略。
- 样本：sample30 只改 IP（.18 → .20）后点“生成”；IP 和网关一起改（192.168.1.100 / 192.168.1.1）后点“生成”。
- Micro/WIN 改的地方和设备名是同两处，每处都是 IP、子网掩码、网关各 4 字节（字节顺序是倒过来存的）：
  - 系统块以太网口设置，紧挨在设备名前面；
  - PN 配置块，紧跟在设备名后面。
- 两个样本之间只差这几个字节。点“生成”顺带的其他变化（CPU 参数块的固件版本改成 V02.05、PN 表标志位 14 → 04）和 IP 无关，工具不做。
- 工程开头还记着“上次通信连接的 PLC 地址”，Micro/WIN 生成后清成了 0。这不属于 PN 配置，工具不改。
- 验证：两个样本互相改，结果逐字节一致；SR40 样本换成 SR60 再改 IP，和改 IP 样本逐字节一致；SR60 换 SR40 再改回 .18，和 SR40 样本逐字节一致。
- 检查规则：IP 不能是网络地址、广播地址、0.x、127.x 或组播地址；子网掩码必须是连续的 1；网关必须和 IP 在同一子网，且不能等于 IP（不用网关写 0.0.0.0）。
- 改子网掩码：第二十五批收到样本，和工具结果逐字节一致。网关写 0.0.0.0 没有样本。
- 下载后 PLC 的 IP 会变，Micro/WIN 的通信设置要用新 IP 才能再连上。PN 控制器那边也要改成一致。
- 编译工程（2026-11-01 编译通过）：`pn_change_ip.json` → `samples/NEW_PN_IP_V1.smart`：模板的 IP 改成 192.168.2.50、网关改成 192.168.2.1，子网掩码和设备名不变。`profinet_address` 已确认，审计里不再标出（`profinet_mask` 第二十五批起也不再标出）。
- 编译时请看一眼：系统块以太网端口和 PROFINET 向导里，IP 都是 192.168.2.50，网关 192.168.2.1，掩码 255.255.255.0，设备名 plc200b2；编译无报错。

## 第二十二批（2026-11-01，改 PN 传送区的起始地址和长度，按 2 个样本做，2026-11-01 编译通过）

- 配置：`"profinet": {"transfer_address": 1160, "transfer_length": 60}`，可以和 name、ip 等写在一起。
- 样本：sample30 的两个传送区（传送区01 为 I、传送区02 为 Q，默认都从字节 1152 起、长 40）：
  - 起始地址都从 1152 改成 1160，点“生成”保存；
  - 长度都从 40 改成 60，点“生成”保存。
- Micro/WIN 改的地方，全部在 PN 配置块里：
  - 起始地址：每个传送区的记录里存字节地址（1152）；文件末尾的地址表再存一次，按位地址（1152×8）。
  - 长度：每个传送区的记录里存长度；子模块记录里每区存两次；另外有 L+3（43→63，每个 IO 连接各一次）和 L+3、L+3、2×(L+3) 一组。
- 验证：两个样本和改 IP 样本之间互相改（单改地址、单改长度、地址长度一起改、再加改 IP），5 种组合都与 Micro/WIN 文件逐字节一致。
- 当时的限制（第二十三批起已放宽：可逐个改、增删，长度 1~128，见下）：
  - 两个传送区一起改，地址相同、长度相同（样本里就是这样）。两个区不同地址或不同长度要先补样本。
  - 长度 40~64：小于 40 时 PROFINET 帧可能要补齐，L+3 等推导值不一定照公式，没有样本；64 以上同样没有样本。
  - 地址 1152~1279：这是工具自定的保守范围，Micro/WIN 实际允许的范围还没确认。
- 符号检查：Micro/WIN 改地址时不会挪符号表里的地址。模板里的 PN 收发符号是按 IW1152/QW1152 起排的，地址改到 1160 后，前 8 个字节的符号就落到传送区外面了。工具默认拒绝，并列出这些符号；设 `address_check: warn` 可以放行。只加长度、不挪地址时不受影响。
- 别忘了：PN 控制器那边（TIA 里的 IDevice 传送区）也要改成同样的地址和长度。
- 编译工程（2026-11-01 编译通过）：`pn_transfer_area.json` → `samples/NEW_PN_TRANSFER_V1.smart`：模板两个传送区改成从 1160 起、长 60。因为 8 个 PN 符号落到传送区外，配置设了 `address_check: warn`。`profinet_transfer` 已确认，审计里不再标出。
- 编译时请看一眼：PROFINET 向导里两个传送区都是起始 1160、长度 60；编译无报错。

## 第二十三批（2026-11-01，传送区逐个改：增、删、改名、单独改长度；删扩展模块，2026-11-01 编译通过）

### 传送区
- 配置：`"profinet": {"transfer_areas": [...]}`，列出改完后**全部**传送区：
  - 改现有区：`{"area": "传送区01", "name": "输入区A", "address": 1152, "length": 64}`，`area` 写现在的名字，其余几项写要改的，不写就不变；
  - 新增：`{"type": "I", "address": 1216, "length": 32}`（`type` 为 "I" 或 "Q"，`name` 可省，默认“传送区03”这样按编号起名）；
  - 没列出的现有区会被删掉。
  - 不能和旧写法 `transfer_address`/`transfer_length` 同时用；旧写法照旧可用（所有区一起改）。
- 样本（都从 sample30 起，点“生成”保存）：传送区01 改名、传送区01 长度改 128、删传送区01、新增传送区03（QB1192 长 40）、新增传送区03（IB1192 长 40）、删传送区01 再新增一个（IB1153 长 1）、8 个传送区（向导最多 8 个）。
- 文件结构：
  - 传送区记录在 PN 配置块里，前面有个数；每个区有编号（1000 起）、长度、名称、类型、起始字节地址。
  - 删掉的区，其他区编号不变（删传送区01 后，剩下的还是 1001、名字还是“传送区02”）。
  - 新区取空着的最小编号（从 1000 起），默认名称跟着编号；记录按编号排序。样本“删传送区01 再新增”：新区是 1000、“传送区01”，排在传送区02 前面。
  - 文件末尾还有一份“期望配置”：两个 IO 连接的数据长度、每个区的子模块记录、地址表，以及几处块长度。工具每次按传送区重新算，并在改前核对原文件和公式一致，不一致就拒绝。
  - IO 数据长度 = 本侧数据合计 + 区个数 + 1，最少 40。比如传送区01 长 128 时，I 侧是 128 + 2 + 1 = 131。
  - 区多了以后子模块块超过 255 字节，Micro/WIN 改写成 `ff` + 两字节长度（8 个区的样本），工具照此处理。
- 验证：7 个样本之间互相改出 14 种组合（改名、改长度、删除、新增 I/Q、删后再新增、3↔8 个区），都和 Micro/WIN 文件逐字节一致。
- 限制：
  - 最多 8 个区（和 PN 向导一致）。
  - 每区长度 1~128，地址在 1152~1279 内，同类型的区不能重叠，名称不能重复（最多 32 字节）。
  - 不能直接改现有区的类型（I↔Q），要删掉再新增。
- 推出来、没有样本的地方（审计备注会写明；NEW_PN_AREAS_V1 编译通过，说明推得没错）：
  - ~~长度小于 40 的区~~（“删后再新增”样本里新区长 1，已证实：不足 40 字节补到 40）；
  - Q 侧合计较长、“IO 数据长度 × 2”超过 255 时，按两字节写入；
  - ~~删区后再新增时新区的编号~~（已有样本：取空着的最小编号）。
  - 这些已由下面的编译工程确认能编译（实机运行未验证）。
- 编译工程（2026-11-01 编译通过）：`pn_transfer_areas_edit.json` → `samples/NEW_PN_AREAS_V1.smart`。在模板上把传送区01 改名“输入区A”、长 64；传送区02（Q）长 128；新增传送区03（I，IB1216 起、长 32）。`profinet_transfer_areas` 已确认，审计里不再标出。
- 8 个区改名工程（2026-11-01 编译通过）：`pn_8_areas_rename.json` → `samples/NEW_PN_8AREAS_RENAME_V1.smart`。8 个区依次改名 PN输入1、PN输出1、PN输入2~6、PN输出2；改回原名后和样本逐字节一致。
- 编译时请看：PROFINET 向导里是 3 个传送区，名称、地址、长度如上；编译无报错。

### 删扩展模块
- Micro/WIN 不能单删中间的模块：按删除键会删掉选中的模块和它下面的全部模块。工具要求模块从 EM0 起连续排列，和这个一致。
- 样本：sample30（DE16、DE16、DR08）删掉最后的 DR08。和工具结果比，只有一处不同：Micro/WIN 在空出的槽位里留了个标记（被删模块的类型号 + `30 00 80`），工具原来写的是全 0。现在工具也照这样写，结果和样本逐字节一致（工程名和保存噪声除外）。
- 一次删多个模块时，工具在每个空出的槽位都写标记，第二十六批的样本已证实。
- 工具现在也能读 Micro/WIN 删过模块的工程，以前会报“扩展模块记录布局未知”。
- 编译工程（2026-11-01 编译通过）：`delete_modules.json` → `samples/NEW_HW_DEL_V1.smart`：模板删掉 EM2 DR08。

## 第二十四批（2026-11-01，带 PN 的工程换成 SR30、ST60，2026-11-01 编译通过）

- 样本：sample30（SR60，带 PN）在 Micro/WIN 里分别换成 ST60、SR30，点“生成”后保存，已复制为 `samples/hw_PN_ST60_generated.smart`、`hw_PN_SR30_generated.smart`。
- 用户确认：CR 开头的 CPU 不支持 PROFINET，所以带 PN 的工程不能换成 CR 系列。
- 工具做法和第十九批一样：CPU 记录、CPU 参数块、PN 里的 CPU 说明文字、型号编号和标志位取自对应样本。
- 验证：sample30、SR40 的 PN 样本用工具换成 ST60 或 SR30，4 种组合都和 Micro/WIN 样本逐字节一致（工程名和保存噪声除外）。
- ST60 也能用在不带 PN 的工程上：已核对 SR30、SR40 的 PN 样本和普通样本，CPU 记录和参数块一字不差，所以 ST60 直接用 PN 样本里的。ST60 板载 36 入/24 出，地址和 SR60 一样。
- 推出来、还没样本的一处：工程里有“系统符号”表时，表里每行有个 CPU 标志位（ST40 是 04，SR 系列是 14）。ST60 还没有带系统符号表的样本，按 ST40 取 04。NEW_HW_PN_ST60_V1 编译通过，说明取 04 没错，审计里不再标出。
- 编译工程（2026-11-01 都编译通过）：
  - `pn_change_cpu_st60.json` → `samples/NEW_HW_PN_ST60_V1.smart`：模板（带 PN、有系统符号表）从 SR60 换成 ST60，模块不变。I/O 地址都还在，没有缺地址的提醒。这个工程用来确认上面推出来的标志位。
  - `pn_change_cpu_sr30.json` → `samples/NEW_HW_PN_SR30_V1.smart`：同一模板换成 SR30。SR30 只有 18 个输入（IB0~IB2），模板程序里有 3 段用到 IB3，所以设了 `address_check: warn`（和换 SR40 时一样）。
- 编译时请看：系统块 CPU 分别是 ST60、SR30；PROFINET 向导里 CPU 显示对应型号，设备名和传送区不变；编译无报错。

## 第二十五批（2026-11-01，改子网掩码样本）

- 样本：sample30 把子网掩码 255.255.255.0 改成 255.255.0.0，点“生成”后保存，已复制为 `samples/pn_mask.smart`。
- Micro/WIN 改的还是第二十一批那两处（系统块以太网口、PN 配置块），掩码 4 字节倒序存。
- 验证：在点过“生成”的 SR60 样本（pn_ip）上，用工具把 IP 改回 192.168.41.18、掩码改成 255.255.0.0，和样本逐字节一致；反过来改回去也和 pn_ip 一致。
  - 直接从 sample30 改会多出几处差异：sample30 没点过“生成”，这些差异就是“生成”带来的，和改掩码无关（第二十一批也是这样）。
- 所以 `profinet_mask` 不再需要编译确认，审计里不再标出，“改子网掩码没有样本”的提醒也去掉了。
- 当时收到的“删除两个模块.smart”和 sample30 完全一样，没有用上；重做的样本见第二十六批。

## 第二十六批（2026-11-01，一次删两个模块的样本）

- 样本：sample30（DE16、DE16、DR08）选中 EM1 按删除，EM1、EM2 一起删掉，只剩 EM0 DE16。已复制为 `samples/hw_two_modules_deleted.smart`。
- 每个空出的槽位都留了标记，类型号是各自被删的模块：EM1 是 `16 30 00 80`（DE16），EM2 是 `02 30 00 80`（DR08）。和工具的写法一样。
- 验证：工具从 sample30 改成只有 DE16，槽位表、I/O 符号表（100 行变 76 行）都和样本逐字节一致。
  - 唯一不同的是 CPU 参数块里的固件版本（sample30 是 V02.08.02，Micro/WIN 存成 V02.05.00）。Micro/WIN 在系统块里点确定就会重写这块，删一个模块的样本也这样，和删模块无关；工具保留原值，NEW_HW_DEL_V1 已证明这样能编译。
- 结论：删模块（一个或多个）不再有推出来的地方。

## 第二十七批（2026-11-02，新建子程序、往子程序追加网络，按 sample36a/36b，2026-11-02 编译通过）

- 样本：`samples/sample36a_base.smart`（hw_B_SR60 另存，MAIN 25 个空网络，SBR_0、INT_0 各 10 个空网络）在 Micro/WIN 里新建一个子程序另存为 `samples/sample36b_new_sbr.smart`。
- 样本结论：Micro/WIN 新建子程序只改这些：
  - 加一个程序块（SBR_1，10 个空网络，第 1 个注释“程序段注释”），放在最后一个子程序后面、INT_0 前面，编号取下一个；
  - MAIN 前面的程序块计数加 1；
  - POU 符号表在最后一个子程序那条后面加一条，表的条数加 1，后面各条开头的序号依次加 1。

  其余只有保存时间、新块的创建时间和块里一段每次保存都不同的字节（块 +89..131）。
- 写法：
  - 顶层加 `"new_pous": ["SBR_1", "阀门控制"]`：建空子程序。名字规则和改名一样（1–23 个 CP936 字节，首位非数字）。
  - 顶层加 `"sbr_networks": [{"pou": "子程序名", "instructions": [...]}]`：往子程序最后面追加网络，指令写法和 `instructions` 相同（子程序里 `#名字` 指它自己的参数/TEMP）。新子程序自带 10 个空网络，追加的从第 11 段开始；想从第 1 段开始写，用 `edit_networks` 的 `replace` 加 `"pou"` 替换空网络。
  - 新建最先执行，所以同一份配置里 `edit_networks`、`sbr_params`、`sbr_networks`、`CALL` 都能直接用新子程序。
- 做法：新块和符号条目取自 36b 里 Micro/WIN 建的 SBR_1，只改编号、名字和时间。时间用工程里已有的最新修改时间，所以同一份配置每次生成结果相同。
- 验证：
  - 工具从 36a 新建 SBR_1，和 36b 除工程名、保存时间、新块时间外逐字节一致（`tests/test_public.py`）。
  - 例子 `new_subroutine.json`：新建 SBR_1 和 `阀门控制`，替换 SBR_1 第 1 段，`阀门控制` 追加 2 段、SBR_0 追加 1 段，MAIN 调用三个子程序。离线 COM 编译 7 个非空网络全部通过、往返一致。
  - 往子程序追加网络和往 MAIN 追加用的是同一段代码，子程序的网络列表和 MAIN 布局相同（改删子程序网络已于第二批编译通过）。
- 会被拒绝的情况：名字重复或不合规；工程里已有库程序块（同一配置里写 `add_library` 没问题：工具先建子程序再加库）；中断程序后面还有子程序；本工程空网络的格式和模板不同。`sbr_networks` 找不到子程序、写 MAIN、写库程序块、指令列表为空也拒绝。
- 编译工程：`examples/output/new_subroutine.smart`，2026-11-02 在 Micro/WIN 里编译通过。`new_pou`、`sbr_append` 不再列在 `needs_official_compile`。

## 第二十八批（2026-11-02，改名程序在用的符号，按 sample37a，2026-11-02 编译通过）

- 样本：`samples/sample37a_symbols_renamed.smart`。用户在 Micro/WIN 里打开例子 `symbols_demo.smart`，把 `DEMO_Stop` 改名为 `停止按钮_改名后`、`DEMO_Speed` 改名为 `SPD`。Micro/WIN 改符号名时程序不跟着改，程序里的两处是用户手动改的。
- 样本结论：
  - 网络里的符号操作数存的是名字本身（长度 1 字节 + CP936 名字），单元、网络里没有别的字段记字节数；
  - 改名后两个名字在工程里各只出现两次：程序网络里一次、符号表里一次；
  - Micro/WIN 保存时给网络加的编译前缀里存的是地址不是名字（查了公开样本和例子里 153 个带前缀、用到符号的网络，前缀里都没有符号名），所以改名不用动前缀。
- 写法：和普通改名一样，`symbol_edits` 里 `{"name": "旧名", "action": "modify", "rename": "新名"}`。以前在用的符号会被拒绝，现在一起改程序里的引用。审计里这项会多一个 `program_refs_renamed: true`，最后有一项 `program_refs` 列出改了哪些名字、几处操作数。同一份配置里连续改名（A→B，再 B→C）也可以，程序只改一次（A→C）。
- 验证：
  - 例子 `symbol_rename_used.json`（在 `symbols_demo.smart` 上做上面两个改名）：改了名的两个网络（MAIN 第 29、30 段）和 sample37a 逐字节一致，符号表的名字、地址、注释也一致（`tests/test_public.py`）。其余网络里只有 Micro/WIN 保存时自己重新排版的两段不同，和改名无关。
  - 工具改完后把改动的操作数换回去，必须和改前逐字节相同，证明没动别的数据；回读确认程序里引用的符号名正是改名后的那套。
  - 离线 COM 编译 5 个非空网络全部通过、往返一致。
- 会被拒绝的情况：新名字和已有符号或程序块重名、和地址写法冲突、不合规；同一配置里改名后又删除这个在用的符号。
- 编译工程：`examples/output/symbol_rename_used.smart`，2026-11-02 在 Micro/WIN 里编译通过。`symbol_rename_used` 不再列在 `needs_official_compile`。

## 第二十九批（2026-11-02，符号地址重叠、删除整张符号表、复制模块的时间、并联短分支排版，2026-11-02 编译通过）

V5 程序检查出来的 4 个工具问题。

- 符号地址重叠：
  - 以前新增符号时地址和已有符号、或程序用到的地址重叠一律拒绝。Micro/WIN 本身允许重叠：用户在 Micro/WIN 里建的 test111/test2026 里 test1 VW7878、test2 VW7879 就重叠，行格式和普通行完全一样，test2026 已编译通过。
  - 写法：`symbols` 每项可加 `"overlap": true`，例如 `{"name": "SPD_Low", "address": "V7310.0", "overlap": true}` 给字 VW7310 的第 0 位起名。审计里这项会多一个 `overlaps` 列出和谁重叠。
  - 宽度相同的重叠（两个名字指同一个地址）还没有 Micro/WIN 样本，仍然拒绝。
- 删除整张符号表：
  - 顶层加 `"delete_symbol_tables": ["表名"]`。表的整段记录（表头和所有行）删掉，表总数减 1；其余表的表号不变（用户在 Micro/WIN 里删过表的 A1_NAMED_BOX_OR_V1 只剩 test 表，表号还是 4）。
  - 会被拒绝：表里有符号正被程序使用（会列出名字）、I/O 或 POU 表、找不到表、删完就没有全局表了。
  - 执行顺序在改删符号之后、新建符号表和新增符号之前，所以可以先用 `symbol_edits` 处理在用的符号，再删表。
- 复制模块（`modules`）的时间：复制的子程序以前带着源子程序自己的创建、修改时间。现在两个时间都用工程里已有的最新修改时间，和新建子程序一样（同一份配置每次生成结果相同）。
- 并联短分支排版：
  - 以前短的分支把导线补在触点前面，为了让竖线不落在导线上。可是 Micro/WIN 保存时把工具生成的模板第 30 段改成了触点靠左、导线补在右边，竖线落在最后一段导线上（`private/micro-win-saved/instruction_template.smart`，已编译），只有竖线标志字节不同。
  - 现在工具按 Micro/WIN 的画法：短分支触点靠左，导线补在右边。
  - 指令模板和 6 个例子（`counter_sr_parallel`、`new_features`、`parallel_flow_and_temp`、`param_types_more`、`complete_demo`、`extended_features`）重新生成，其中 `complete_demo`、`extended_features`、`new_features` 同时带上了复制模块的新时间。用离线 COM 汇编器编译新旧两版对比：模板和其中 5 个例子的机器码完全相同；`new_features` 第 32 段（第二个分支本身又是并联）的指令顺序变了，旧版是 a·b + c + d，新版先算 (c + d) 再和 a·b 并联，逻辑相同。
- 例子 `symbol_cleanup.json`（在 `symbols_demo.smart` 上）：删掉空表 `表格 1`；给 DEMO_Speed 的第 0 位起名 `SPD_Low`、DEMO_Total 的高字起名 `Total_Hi`（都加 `overlap`）；两个网络用这两个符号，其中一个是短分支并联。离线 COM 编译 7 个非空网络全部通过、往返一致。
- 验证（`tests/test_public.py`）：新建一张表再删掉，和原工程逐字节相同；删表后其余表号不变；复制的子程序时间等于工程最新修改时间；6 个新负例。
- 编译工程：`examples/output/symbol_cleanup.smart` 和 `examples/output/new_features.smart`，2026-11-02 在 Micro/WIN 里编译通过。

## 第三十批（2026-11-02，改 I/O 符号的名字和注释，2026-11-02 编译通过）

- 以前 `symbol_edits` 只改普通全局符号表，I/O 符号（`CPU_输入0` 这类）不能改。
- 样本结论：I/O 符号表的行和全局符号表的行格式相同。sample30 里 Micro/WIN 改过名的 I/O 符号（`WATCH01_____________`，I13.3）和默认行相比只有名字不同。
- 写法：和改普通符号一样，例如 `{"name": "CPU_输入0", "action": "modify", "rename": "启动按钮", "comment": "现场启动按钮"}`。审计里这项多一个 `io: true`。
  - 只能改名、改注释。I/O 符号的地址和行是硬件决定的，改地址、删除会被拒绝。
  - 程序里在用的 I/O 符号改名时，程序里的引用一起改（同第二十八批）。
  - 改名后的 I/O 符号在之后改硬件（`hardware`）时，只要地址还在就会保留。
  - 系统符号表、POU 表、PROFINET 表里的符号仍然不能改。
- 例子 `io_symbols.json`（在 `symbol_cleanup.smart` 上）：`CPU_输入0` 改名为 `启动按钮` 并加注释，`CPU_输入1` 只加注释，`CPU_输出7` 改名为 `运行指示灯` 并加注释，再写一个网络用这几个名字。离线 COM 编译 8 个非空网络全部通过、往返一致。
- 验证（`tests/test_public.py`）：符号表各表行数不变、地址不变；再把 `启动按钮` 改名为 `启动`，程序里那 1 处引用跟着改。新负例：改 I/O 符号地址、删 I/O 符号、改成已有的名字；原来“改 I/O 符号注释被拒绝”的负例换成“改系统符号被拒绝”。
- 编译工程：`examples/output/io_symbols.smart`，2026-11-02 在 Micro/WIN 里编译通过。

## 第三十一批（2026-11-02，没有 PROFINET 表的工程也能加 Modbus 库，2026-11-02 编译通过）

- 问题：从 hw_B_SR60 派生的工程（sample36a、module_base、指令模板和以它为源的例子）用 `add_library` 加 Modbus 库，报“符号表结尾未知”。
- 原因：工具在最后一张符号表后面找一个固定的 14 字节标记来定位插入点，标记里有一个字节在两类工程里不同：
  - 有 PROFINET IDevice 表的工程（sample30 一系、A1 客户工程）是 4；
  - 没有 PROFINET 表的工程（hw_A~G、sample36a 等）是 1。
  - 公开样本、例子输出和私有样本共 244 个工程全都符合这个规律，没有例外。Micro/WIN 加库前后（35a → 35b）这个字节不变。
- 修改：标记里这个字节允许 1 或 4，加库时保持原值不动。库符号表还是放在最后一张符号表后面（没有 PROFINET 表时就在 I/O 符号表后面），内容和以前一样。
- 例子 `add_modbus_library_hw_b.json`（在 `samples/hw_B_SR60.smart` 上，VB4000，两个调用同 `add_modbus_library.json`）：库子程序编号 1~3（接在 SBR_0 后面），MBUSM2 是中断 1（接在 INT_0 后面）。离线 COM 编译 2 个调用网络都通过；和 35a 版相比只差子程序编号。
- 验证（`tests/test_public.py`）：hw_B_SR60 加库后程序块顺序、编号正确；插入的库符号表除 MBUSM1/MBUSM2 编号外和 Micro/WIN 的 35b 逐字节相同；那个字节仍是 1。
- 这个例子同时覆盖了以前没编译确认的“工程里已有中断程序”（`modbus_library_after_int`），新增特性标记 `modbus_library_no_profinet`。
- 编译工程：`examples/output/add_modbus_library_hw_b.smart`，2026-11-02 在 Micro/WIN 里编译通过。
