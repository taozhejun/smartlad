# SMART 工程工具：功能总览与使用手册

> 2026-11-02 公开版：工具不再依赖客户工程。指令库的基础工程换成 `samples/instruction_template.smart`（由 `examples/named/instruction_template.json` 在 Micro/WIN 新建的 `hw_B_SR60` 上生成，单元和操作数与原客户工程逐字节相同）；全部例子改用公开样本作源，输出在 `examples/output/`；测试合并为 `tests/test_public.py`。客户工程、由它派生的编译工程（A1_*、NEW_*、official_* 等）、旧例子和旧测试移到 `private/`（不发布）。下文提到的这些编译工程都在 `private/samples/`。

> 2026-11-02 目录整理：代码在 `src/`，测试在 `tests/`，配置在 `examples/named/`（命名配置）（编码配置在 `private/examples/generate/`），文档在 `docs/`，官方样本移进 `samples/`。同日文件名改为英文：`测试工程/` → `samples/`，`命名配置_完整业务.json` → `complete_demo.json` 等，对照表见 [renamed-files.md](renamed-files.md)。历史章节里的旧路径指整理前的平铺目录。

> 2026-10-29 更新：推荐入口改为 `smart_named.py`（命名配置）；同日扩展 13 种新指令、比较触点、I/Q/M 区、符号、改删网络、模块条件、5 个业务模板、地址冲突检查和离线模拟。`smart_generate.py` 保留为底层入口。同日再加：并联（OR）分支、下降沿 N/取反 NOT、更多比较、12 种新指令、定时器编号检查、符号改名/改地址/删除、子程序网络改删、网络标题和注释（这批已由 `A1_NAMED_NEXT_V1` **官方编译通过**）。阅读顺序：本节 → 下一节 smart_generate → 历史手册内容。

## 推荐入口：smart_named.py（命名配置）

用指令名和参数名写配置，不用查指令编号、参数索引或地址区代码。完整说明见 [named-tool-guide.md](named-tool-guide.md)，本节只列要点。全程离线，不启动 GUI/COM，不连接 PLC。

### 运行

在项目根目录用**默认 Python（3.14）**执行：

```bash
python -X utf8 src/smart_named.py examples/named/complete_demo.json
python -X utf8 tests/test_public.py
```

**不要用** 32 位 `py312` 解释器：它的 `python312._pth` 不把脚本目录加入搜索路径，会报 `ModuleNotFoundError`。

输出已存在时拒绝覆盖，重跑前修改配置中的 `output`。指令库的基础工程为 `samples/instruction_template.smart`（重建：`python -X utf8 src/smart_named.py examples/named/instruction_template.json`，输出须先挪开）。

### 配置项

| 字段 | 作用 | 示例 |
|---|---|---|
| `modules` | 复制带参数子程序并在 MAIN 调用；`bindings` 用真实参数名；可选 `enable` 自定义调用条件 | `{"source_pou":"SBR_0","name":"条件泵","enable":["V6700.0","P"],"bindings":{"InWord":"IW0","OutWord":"MW12"}}` |
| `instructions` | 每条生成一个独立网络；可写对象或一行文本 | `instruction SUB_I enable SM0.0 IN1 100 IN2 VW6400 OUT VW6402` |
| `business` | 业务模板：对象（旧启停报警）或模板数组 | 见下文“业务模板” |
| `symbols` | 向全局符号表新增符号（先填该表空行）。地址和已有符号或程序用到的地址重叠时默认拒绝；加 `"overlap": true` 允许（如给字里的一位单独起名），宽度相同的重叠仍拒绝 | `{"name":"EXT_Speed","address":"VW6600","comment":"速度","table":"表格 1"}` |
| `edit_networks` | 删除、替换或改注释已有网络（按原网络号）；`pou` 指定子程序名，省略为 MAIN | `{"network":29,"action":"delete"}`、`{"pou":"SBR_0","network":2,"action":"replace","instruction":"...","comment":"..."}`、`{"network":1,"action":"comment","comment":"..."}` |
| `new_pous` | 新建空子程序（和 Micro/WIN 新建的一样带 10 个空网络），放在已有子程序后面、中断程序前面，编号自动取下一个；之后可用 `sbr_networks` 追加、`edit_networks` 替换空网络、`sbr_params` 加参数、`CALL` 调用 | `["SBR_1", "阀门控制"]` |
| `sbr_networks` | 往子程序最后面追加网络，指令写法和 `instructions` 相同 | `[{"pou":"SBR_0","instructions":[{"instruction":"COIL","enable":"I0.2","OUT":"Q0.2"}]}]` |
| `delete_pous` | 删除整个子程序（须已没有调用；可在同一配置里先用 edit_networks 删调用网络）；不能删 MAIN、中断、库程序块 | `["动作累计模块"]` |
| `add_library` | 给没有 Modbus 库的工程加上 Modbus RTU 主站库（MBUS_CTRL、MBUS_MSG），并分配库存储区（占 286 字节）；之后同一配置里可直接写 MBUS_CTRL/MBUS_MSG 调用，DataPtr 写 `&VB3200` 这种取地址 | `{"name": "modbus_rtu_master", "base": "VB4000"}` |
| `symbol_tables` | 新建全局符号表（排在已有全局表后面，带 5 个空行；`rows` 可改空行数）。之后 `symbols` 用 `"table"` 往里加符号，超过空行数自动追加。格式取自用户在 Micro/WIN 新建的样本 test111.smart，逐字节一致；`test2026.smart`（新表 + 6 个符号，含追加行）**用户确认官方编译成功**（2026-10-29） | `["test", {"name":"电机控制","rows":5}]` |
| `delete_symbol_tables` | 删除整张全局符号表（表里的符号程序都没在用才行；I/O、POU 表不能删；至少留一张全局表）。其余表的表号不变 | `["表格 1"]` |
| `sbr_params` | 给子程序加参数或临时变量（IN/IN_OUT/OUT/TEMP），可选 `before`/`after` 指定位置、`comment` 注释；L 地址和能流标志自动重排。类型：IN 为 BOOL/BYTE/WORD/INT/DWORD/DINT/REAL/STRING，IN_OUT、OUT、TEMP 为 BOOL/BYTE/WORD/INT/DWORD/DINT/REAL（STRING 只能做 IN）。格式取自 sample30→31、31→32/33、32c→32d、32d→32e，逐字节一致；OUT INT/DWORD、TEMP BYTE/WORD/DINT/REAL 已官方编译（A1_NAMED_PARAM_TYPES3_V1）；原有类型已官方编译（A1_NAMED_INSTR_PARAM_V1、A1_NAMED_PARAM_CALL_V1，2026-10-30），IN_OUT INT/DWORD/DINT/REAL 和 OUT DINT/REAL 已官方编译（A1_NAMED_PARAM_TYPES2_V1）。子程序已有程序时也能在中间插参数：指令按参数名引用，不用改（sample32i/32j，A1_NAMED_PARAM_MOVE_V1 **已官方编译**）；子程序里有认不出的直接地址操作数时拒绝；BOOL 参数地址最多到 L31.7。子程序已被调用时用 `call_binding`（所有调用共用）或 `call_bindings` `{"MAIN:12": 值}` 给新引脚接线，工具把已有调用一起补上（sample32f/32g，A1_NAMED_CALL_UPDATE_V1 **已官方编译**） | `{"pou":"SBR_0","name":"P_INT","dir":"IN","type":"INT","before":"TESTIN","comment":"整数输入"}` |
| `main_temps` | 给 MAIN 加临时变量，类型 BOOL/BYTE/WORD/INT/DWORD/DINT/REAL，可带 `comment`，L 地址自动排（sample32c，逐字节一致；A1_NAMED_PAR_TEMP_V1 **已官方编译**）。CALL 里 STRING 输入的实参也是 DWORD 临时变量，工具自动按 Micro/WIN 绑定后的存法写（sample33；A1_NAMED_PARAM_CALL_V1 **已官方编译**；旧写法 type `STRING` 仍可用） | `{"name":"T_INT","type":"INT","comment":"整数"}` |
| `symbol_edits` | 删除或修改已有符号：`rename`、`address`、`comment` 可任选 | `{"name":"Spare_1","action":"delete"}`、`{"name":"Spare_3","action":"modify","address":"VW7320"}` |
| `address_check` | 地址冲突检查：`error`（默认）/`warn`/`off` | `"warn"` |
| `allow_existing` | 允许有意写入的已用地址 | `["VW1112","T37"]` |

完整示例：`complete_demo.json`（V2 已编译）、`extended_features.json`（EXT_V2 已编译）和 `new_features.json`（NEXT_V1 已编译）。

`instructions` 的对象写法可加 `"title"`（≤127 字节）和 `"comment"`（≤4096 字节），写入该网络的标题和注释。

### 条件写法（enable）

- 位地址：`I0.0`、`Q2.1`、`M5.0`、`V6200.0`；T/C 状态位：`T37`、`C40`；已有或新增符号名：`Clock_1s`、`EXT_Enable`。
- SM 位通过符号表使用：`SM0.0`（Always_On；工程没有系统符号表时直接写 SM0.0 地址，A1_NAMED_HEX_V2 **已官方编译**）、`SM0.1`（First_Scan_On，上电首扫）、`SM0.5`（Clock_1s）；没有符号的 SM 地址会报错。
- `!` 前缀为常闭；数组为串联；数组里写 `"P"` 表示在该位置放上升沿（不能放第一个）；`edge=true` 等于在最后加 `P`。
- 数组里写 `"N"` 放下降沿，写 `"NOT"` 把前面整段条件取反（都不能放第一个）。
- 并联：数组里放 `{"or": [分支1, 分支2, ...]}`，至少 2 个分支；每个分支是一个触点或一个串联数组，分支里可再嵌套 `or`。例：启停自锁 `[{"or":["Start","Run"]}, "!Stop"]`。分支不能以 P/N/NOT 开头。计数器的 enable 不支持并联；但计数器不写 enable 时，CU/R/CD/LD 各输入本身可以并联，SR/RS 的输入也可以并联（sample32o，A1_NAMED_BOX_OR_V1 **已官方编译**）。
- 比较触点：`"左 运算 右"`，运算为 `==`、`<>`、`>=`、`<=`、`>`、`<`。类型按左侧宽度判断：VB→字节，VW→INT，VD→DINT（右侧是小数时为 REAL）。也可在运算后写 B/I/D/R 指定，如 `"VD7030 <R VD7034"`。字节和 INT 的 `>`、`<` 对常量会改写成 `>= n+1` / `<= n-1`。DINT 不能和小数比较，字节常量须在 0–255。

### 地址与参数

- 地址区：I/Q/V/M 的位、字节（IB/QB/VB/MB）、字（IW/QW/VW/MW）、双字（ID/QD/VD/MD），M 区 0–31 字节。输入区 I 和指向 I/SM 的符号不能作输出。
- 参数可写地址或符号名，符号宽度须与参数一致。
- 常量：INT 输入可用 −32768..32767；DINT 输入（*_DI 的 IN1）可用 32 位整数；REAL 输入可用小数；BLKMOV_W 的 N 为 1–255；MOV_B/MOV_DW 的 IN 也可写常数。整数常数都可以写十六进制字符串 `"16#FF"`（含比较触点右侧和 CALL 常数实参；REAL 和输出不行）（sample32q，A1_NAMED_HEX_V1 **已官方编译**）。
- 模块实参按模板参数宽度识别（位/字节/字/双字）。名称以 `In` 开头的输入参数可绑常量。已有模板的参数类型都支持。给子程序新增参数定义用 `sbr_params`（已被调用的子程序会同时补好已有调用，见上表）。在 MAIN 里调用任意子程序用 `CALL` 指令（见下）；在子程序里调用别的子程序，用 `edit_networks` 的 `replace` 加 `"pou"`，实参可写 `"#参数名"` 引用所在子程序自己的参数/TEMP（sample32k，A1_NAMED_SBR_CALL_V1 **已官方编译**）。

### 支持的指令（28种 + 第三批 8 种）

- 全部 28 种均已官方编译：
  - A1_NAMED_COMPLETE_V2：ADD_I、MOV_B、MOV_W、MOV_DW、MOV_R、TON、TOF、TONR、CTU、CTD、CTUD、SET、RESET、COIL、INC_W。
  - A1_NAMED_EXT_V2：SUB_I、MUL_I、DIV_I、ADD_DI、SUB_DI、MUL_DI、DIV_DI、ADD_R、SUB_R、MUL_R、DIV_R、BLKMOV_W、INV_DW，以及比较触点 ==I/<>I/>=I/<=I/>=B。
- 本批新增 12 种（A1_NAMED_NEXT_V1 已官方编译）：INC_DW、DEC_W、DEC_DW、INV_W、MUL（INT×INT→DINT）、DIV（INT÷INT→DINT：高字余数、低字商）、WAND_W、WOR_W、WXOR_W、WAND_DW、WOR_DW、WXOR_DW。字逻辑的 IN1/IN2 只接受地址，不接受常量。
- `CALL`（调用子程序，格式取自 sample33，A1_NAMED_PARAM_CALL_V1 **已官方编译**）：`{"instruction":"CALL","pou":"SBR_0","enable":"V3100.0","bindings":{"参数名":"地址/符号/常数"}}`。`bindings` 须给出全部 IN/IN_OUT/OUT 参数；IN 的 BYTE/WORD/INT/DWORD/DINT/REAL 可绑常数（BYTE/WORD/DWORD 按官方 MBUS 写法，A1_NAMED_CALL_CONST_V1 **已官方编译**）；STRING 输入绑 MAIN 的 DWORD 临时变量（`"#T_STR"`）：用 `main_temps` 新建的按 Micro/WIN 的 STRING 存法写；已有的普通 DWORD 也可以绑（sample32l/32m，A1_NAMED_STR_DWORD_V1 **已官方编译**）。MAIN 临时变量本身不能是 STRING 类型；能流输入（紧跟 EN 的 BOOL 输入，如 MBUS_CTRL 的 Mode）绑触点条件，如 `"TESTIN":["V3100.4","!V3100.5"]`，单独占一行连到框上；格式取自 sample32b 和官方 MBUS 调用，A1_NAMED_FLOW_CALL_V1 **已官方编译**。这时 EN 也可以并联，调用框在并联占的行里空出续行（sample32c，A1_NAMED_PAR_TEMP_V1 **已官方编译**）。能流输入本身也可以并联；MAIN 临时变量可绑到类型相同的任何参数（`"#T_R"`）（sample32d，A1_NAMED_PARAM_TYPES2_V1 **已官方编译**）。
- 第三批 8 种（单元取自用户样本 sample30，A1_NAMED_INSTR_PARAM_V1 **已官方编译**）：I_DI、DI_R、ROUND、TRUNC（`IN`/`OUT`）；SHL_W、SHR_W（`IN`/`N`/`OUT`，N 为 0–255 或字节地址）；SR（`S1`/`R`/`OUT`，置位优先）、RS（`S`/`R1`/`OUT`，复位优先），SR/RS 不用 enable，每个输入是触点、串联数组或并联 `{"or": [...]}`（并联见第十四批，A1_NAMED_BOX_OR_V1 **已官方编译**）。
- 未登记的指令直接报错，不猜编号。

### 定时器编号检查

按 S7-200 SMART 规则检查编号，错了直接报错：
- TONR 只能用 T0–T31、T64–T95；TON/TOF 只能用 T32–T63、T96–T255。
- 时基：每段第一个是 1 ms，接下来四个 10 ms，其余 100 ms（如 T32 1 ms、T33–T36 10 ms、T37–T63 100 ms）。审计文件的网络项会写出 `time_base_ms`。

### 符号修改与删除（symbol_edits）

- `delete`：该行变成空行，其余行不动。
- `modify`：`rename` 改名，`address` 改地址，`comment` 改注释。
- 改名程序里在用的符号时，工具把所有程序块（MAIN、子程序、中断）里引用这个名字的地方一起改掉（Micro/WIN 自己改名不会同步程序，要手动改）。
- 以下情况会报错：
  - 程序里在用的符号不能删；改地址时宽度必须不变。
  - I/O 符号表里的符号只能改名、改注释（地址和行由硬件决定，不能改地址、不能删）；系统符号表、POU 表里的符号不能改。
  - 新名字或新地址与已有符号冲突。
- 执行顺序：先新建子程序（`new_pous`），再加库（`add_library`），再改删符号，再删除整张符号表，再新建符号表，再新增符号，再改删网络，再删除子程序（`delete_pous`），再追加模块，再往子程序追加网络（`sbr_networks`），最后追加 MAIN 指令。

### 业务模板

`business` 写成数组，每项带 `template`：

| 模板 | 必填 | 可选 | 行为 |
|---|---|---|---|
| `start_stop_alarm` | start stop fault done reset running alarm timer timeout_ticks count status | `power_on_init`、`start_edge` | 原启停/超时报警/计数/状态。`power_on_init` 用 SM0.1 清运行和报警；`start_edge:"button"` 把 P 紧跟启动按钮，按住启动等联锁解除也不会自启，必须松开再按 |
| `start_stop` | start stop output | fault、power_on_init | 双按钮启停（停止、故障优先） |
| `fwd_rev` | forward reverse stop forward_out reverse_out | fault、power_on_init | 正反转互锁：一个方向运行时另一方向不能启动，须先停 |
| `flash` | alarm lamp | ack + ack_memory、clock（默认 SM0.5） | 报警未确认时闪烁，确认后常亮，报警消失灯灭 |
| `sequence` | step（字） start steps[{when, output}] | reset、loop、power_on_init | 顺序步：0 空闲，1..n 步；每扫描最多跳一步；各步输出不得重复 |

旧写法（对象且无 `template`）照旧，生成结果与 V2 逐字节一致。

### 地址冲突检查

默认开启。规则如下：
- 新写入的直接地址若与源工程已使用的地址（全部程序块操作数和符号表地址）重叠，报错。
- 新写入之间宽度不同而重叠也报错，例如 VW6000 和 V6001.0。
- 按符号名写入视为有意使用，不报错。
- `allow_existing` 可放行指定地址；`address_check:"warn"` 只在审计文件里记录。
- 被删除或替换的网络不计入“已使用”。

### 离线模拟（smart_sim.py）

逐扫描解释生成的网络，覆盖：
- 常开、常闭、P、N、NOT 和全部比较触点（字节/INT/DINT/REAL）；
- 并联分支（按竖线逐列求值）；
- 线圈和 S/R；
- TON/TOF/TONR，按 1 次扫描 = 1 个时基计时；
- 三种计数器；
- MOV、算术、加减 1、取反、MUL/DIV、字逻辑、BLKMOV_W。

遇到不认识的单元直接报错。场景文件格式见 `smart_sim.py` 开头说明：

```bash
python -X utf8 src/smart_sim.py 场景.json
```

它不是 PLC，也不是官方仿真：没有 I/O 刷新时序和中断，SM 只模拟 SM0.0/0.1/0.5。

### 验证状态

下表是开发时的官方编译记录。这些编译工程大多以客户工程为源，现放在 `private/samples/`，不发布；表里的 `samples/` 路径即指那里。公开例子改用公开样本作源后重新生成，审计里没有 `needs_official_compile`：用到的指令、操作数、结构都已由下表的编译证明。其中 PN、硬件类例子原来的源（带 PN 的客户工程）与公开的 sample30 硬件相同（SR60 + DE16、DE16、DR08，PROFINET IDevice）。

| 工程 | 状态 |
|---|---|
| `private/samples/A1_NAMED_COMPLETE_V2.smart` | **用户确认官方编译成功**。MAIN 124 网络：原 103 个；104–106 模块调用（SBR20–22）；107 ADD_I；108–110 计数器；111 MOV_R；112–124 业务 |
| `private/samples/A1_NAMED_EXT_V1.smart` | 官方编译失败（网络126 错误33：新符号 Q2.1 与 I/O 表 CPU_输出17 重复），已作废 |
| `private/samples/A1_NAMED_EXT_V2.smart` | 修复后由 `extended_features.json` 重新生成。扩展测试、模拟通过；COM 编译检查 213 个非空网络全部编译、192 个反汇编往返一致、21 个带参调用未验证、0 失败。**用户确认官方编译成功**（2026-10-29） |
| `private/samples/A1_NAMED_NEXT_V1.smart` | 由 `new_features.json` 生成，**用户确认官方编译成功**（2026-10-29）。MAIN 133 网络：原 103 个（第 1 段改了注释）；104 OR 条件的模块调用；105–109 并联；110–111 N/NOT；112–119 比较；120–131 新指令；132–133 TON T120 / TONR T20。子程序：一个删第 11 段、改第 1 段注释，另一个第 21 段替换。符号：删 1、改名 1、改地址 1、改注释 1、新增 3。新功能测试和模拟全部通过；COM 编译检查 0 失败、0 往返不一致，跳过 7 个它不认识的网络（DEC_DW、6 个字逻辑） |

| `private/samples/A1_NAMED_INSTR_PARAM_V1.smart` | 由 `new_instructions_and_params.json` 从 sample30 生成，**用户确认官方编译成功**（2026-10-30）。MAIN 末尾 8 段：I_DI、DI_R、ROUND、TRUNC、SHL_W、SHR_W、SR、RS（离线模拟通过）；SBR_0 加 5 个参数：P_IN1（IN BOOL L0.1）、P_INW（IN INT LW1）、P_INOUT1（IN_OUT BOOL L3.1）、P_OUT1（OUT BOOL L3.3）、P_OUTW（OUT INT LW4），原 TESTINOUT/TESTOUT 移到 L3.0/L3.2（文中 INT 实为 WORD，配置已改名，重新生成字节不变） |
| `private/samples/A1_NAMED_PARAM_CALL_V1.smart` | 由 `param_types_and_calls.json` 从 sample31 生成，**用户确认官方编译成功**（2026-10-30）。SBR_0 加 14 个参数：P_BYTE/P_WORD/P_INT/P_DWORD/P_DINT/P_REAL/P_STR（IN，LB0–LD17，3 个带注释）、P_IOB/P_IOW（IN_OUT）、P_OB/P_OW（OUT）、T_BOOL/T_INT/T_DW（TEMP）；原 BOOL 参数移到 L21.0 起，TESTIN 不再是能流输入。MAIN 加临时变量 T_STR（LD0）。MAIN 第 11、12 段调用 SBR_0（P_STR 绑 #T_STR）（第 12 段带常数 -123、100000、2.5 和并联条件） |
| `private/samples/A1_NAMED_PARAM_MOVE_V1.smart` | 由 `insert_param_with_code.json` 从 sample32i 生成，**已官方编译（2026-10-31）**。SBR_0 已有程序（`#test3` 触点、`MOV_W #IO1 → #OU6`）且被 MAIN 第 9 段调用；在中间插入 test_新（IN BOOL）、OU新（OUT BOOL，L30.0）、OU_W新（OUT WORD，OU6 移到 LW37），调用自动补引脚 |
| `private/samples/A1_NAMED_DEL_SBR_V1.smart` | 由 `delete_subroutine.json` 从 A1_NAMED_COMPLETE_V2 生成，2026-10-31 官方编译通过。删 MAIN 第 106 段调用和子程序 `动作累计模块`（编号最大，后面还有中断程序） |
| `private/samples/A1_NAMED_DEL_SBR_GAP_V1.smart` | 由 `delete_subroutine_gap.json` 从 A1_NAMED_COMPLETE_V2 生成，2026-10-31 官方编译通过。删 MAIN 第 104 段调用和子程序 `泵`（编号 20，删后编号留空） |
| `private/samples/NEW_MODBUS_LIB_V1.smart` | 由 `add_modbus_library.json` 从 sample35a（新建空工程）生成，2026-11-01 官方编译通过。加库（VB4000~VB4285）、MBUS_CTRL 初始化、MBUS_MSG 读 1 号从站 |
| `private/samples/NEW_MODBUS_LIB_SBR_V1.smart` | 由 `add_modbus_library_existing_sbr.json` 从 sample33r（已有 SBR_0、SBR_1）生成，2026-11-01 官方编译通过。库放在 VB2000~VB2285，调用同上 |
| `private/samples/NEW_HW_MOD_V1.smart` | 由 `add_modules.json` 从带 PN 的模板（客户工程）生成，2026-11-01 官方编译通过。在 SR60 + DE16、DE16、DR08 后加 EM3 AE04、EM4 DT16，原模块记录、PN 配置和改过名的 I/O 符号保留 |
| `private/samples/NEW_HW_CPU_V1.smart` | 由 `change_cpu.json` 从硬件样本 D 生成，2026-11-01 官方编译通过。SR60 改成 ST40，模块改成 DE16、DR08、AE04、AQ04 |
| `private/samples/NEW_PN_NAME_V1.smart` | 由 `pn_rename.json` 从带 PN 的模板生成，2026-11-01 官方编译通过。PROFINET 设备名 plc200b2 改成 plc200-line2 |
| `private/samples/NEW_PN_AREAS_V1.smart` | 由 `pn_transfer_areas_edit.json` 从带 PN 的模板生成，2026-11-01 官方编译通过。传送区01 改名“输入区A”、长 64；传送区02 长 128；新增传送区03（IB1216 起、长 32） |
| `private/samples/NEW_PN_8AREAS_RENAME_V1.smart` | 由 `pn_8_areas_rename.json` 从 8 个传送区的样本生成，2026-11-01 官方编译通过。8 个区依次改名 PN输入1、PN输出1、PN输入2~6、PN输出2，地址和长度不变 |
| `private/samples/NEW_HW_DEL_V1.smart` | 由 `delete_modules.json` 从带 PN 的模板生成，2026-11-01 官方编译通过。删掉 EM2 DR08（空槽位按 Micro/WIN 的方式标记） |
| `private/samples/NEW_PN_TRANSFER_V1.smart` | 由 `pn_transfer_area.json` 从带 PN 的模板生成，2026-11-01 官方编译通过。两个传送区改成从 1160 起、长 60 |
| `private/samples/NEW_PN_IP_V1.smart` | 由 `pn_change_ip.json` 从带 PN 的模板生成，2026-11-01 官方编译通过。IP 改成 192.168.2.50，网关改成 192.168.2.1 |
| `private/samples/NEW_HW_PN_CPU_V1.smart` | 由 `pn_change_cpu.json` 从带 PN 的模板（客户工程）生成，2026-11-01 官方编译通过。SR60 换成 SR40，PN 配置里的 CPU 型号一起改，模块不变 |
| `private/samples/NEW_HW_PN_ST60_V1.smart` | 由 `pn_change_cpu_st60.json` 生成，2026-11-01 官方编译通过。同一模板换成 ST60；系统符号表的 CPU 标志位（按 ST40 取 04）由此确认 |
| `private/samples/NEW_HW_PN_SR30_V1.smart` | 由 `pn_change_cpu_sr30.json` 生成，2026-11-01 官方编译通过。同一模板换成 SR30（IB3 在 SR30 上没有，address_check 设为 warn） |
| `private/samples/A1_NAMED_HEX_V2.smart` | 由 `hex_constants.json` 从 sample32p 生成，**已官方编译**（没有补系统符号表）。内容同 V1，SM0.0 写成地址（32p 没有系统符号表） |
| `private/samples/A1_NAMED_HEX_V1.smart` | 由 `hex_constants.json` 从 sample32p 生成，用户补回系统符号表后**已官方编译**。MAIN 第 1–11 段：MOV_B/W/DW 十六进制常数（1–3 段同样本32q）、16#FFFF、16#5、16#FFFFFFFF、MOV_DW/MOV_B 十进制常数、比较触点和 ADD_I、CTU 的 PV 写十六进制 |
| `private/samples/A1_NAMED_BOX_OR_V1.smart` | 由 `counter_sr_parallel.json` 从 sample32n 生成，**已官方编译**。MAIN 第 2–9 段：CTU/SR/CTD/RS 的输入并联（2–5 段同样本32o）、CTU 的 R 并联、SR 三路并联、CTUD 的 CD 并联、不写 enable 的单触点 CTU |
| `private/samples/A1_NAMED_STR_DWORD_V1.smart` | 由 `dword_temp_string.json` 从 A1_NAMED_STR_DWORD_BASE（`dword_temp.json` 从 sample32l 加普通 DWORD 临时变量 dw2）生成，**已官方编译**。MAIN 第 9 段调用 SBR_1，STRING 输入 STR1 接 `#dw2` |
| `private/samples/A1_NAMED_SBR_CALL_V1.smart` | 由 `nested_subroutine_call.json` 从 sample32k 生成，**已官方编译（2026-10-31）**。SBR_0 第 4 段调用 SBR_1（IO1 接 SBR_0 自己的参数 `#test3`），第 5 段调用 SBR_1（EN 并联，IO1 接 V300.3） |
| `private/samples/A1_NAMED_CALL_UPDATE_V1.smart` | 由 `add_param_to_called_sbr.json` 从 A1_NAMED_PARAM_TYPES2_V1 生成，**用户确认官方编译成功**（2026-10-31）。SBR_0 已被 MAIN 第 11、12 段调用；加 TESTIN3（第三个能流输入）、P_W（IN WORD）、IO_W（IN_OUT WORD）、OUT_W（OUT WORD）、T_X（TEMP INT），两段调用自动补上新引脚（每段接线不同，含并联和常数） |
| `private/samples/A1_NAMED_CALL_CONST_V1.smart` | 由 `constant_actuals.json` 从 A1_NAMED_PARAM_CALL_V1 生成，**用户确认官方编译成功**（2026-10-31）。MAIN 末尾加 2 段 SBR_0 调用：BYTE/WORD/DWORD 输入绑常数（2、1000、9600 与官方 MBUS 写法相同；1、65535；100000 大于 65535），INT/DINT/REAL 含负数 |
| `private/samples/A1_NAMED_PARAM_TYPES3_V1.smart` | 由 `param_types_more2.json` 从 sample31 生成，**用户确认官方编译成功**（2026-10-30）。SBR_0 加 OUT INT、2 个 OUT DWORD、TEMP BYTE/WORD/DINT/REAL；MAIN 加 2 个临时变量；第 11 段 OUT 比左侧参数多，第 12 段 OUT 绑临时变量 |
| `private/samples/A1_NAMED_PARAM_TYPES2_V1.smart` | 由 `param_types_more.json` 从 sample31 生成，**用户确认官方编译成功**（2026-10-30）。SBR_0 加第二个能流输入 TESTIN2 和 IN_OUT INT/DWORD/DINT/REAL、OUT DINT/REAL 参数；MAIN 加 4 个临时变量；第 11 段能流输入并联、参数绑临时变量，第 12 段 EN 和 TESTIN2 并联、参数绑 V 区 |
| `private/samples/A1_NAMED_PAR_TEMP_V1.smart` | 由 `parallel_flow_and_temp.json` 从 sample31 生成，**用户确认官方编译成功**（2026-10-30）。MAIN 加 7 个临时变量（BOOL/BYTE/WORD/INT/DWORD/DINT/REAL，3 个带注释）；第 11 段 EN 两路并联，第 12 段 EN 串联加三路并联，TESTIN 都是能流输入 |
| `private/samples/A1_NAMED_FLOW_CALL_V1.smart` | 由 `power_flow_call.json` 从 sample31 生成，**用户确认官方编译成功**（2026-10-30）。SBR_0 的 TESTIN 是能流输入；MAIN 第 11 段 EN、TESTIN 各接一个触点，第 12 段 EN 串联两个触点、TESTIN 串联常开+常闭+上升沿，其余参数绑地址 |

- 测试：`python -X utf8 tests/test_public.py`：指令模板自我重建、`examples/named/` 全部 40 个例子重新生成并与 `examples/output/` 逐字节一致，以及在公开样本上的 Micro/WIN 逐字节复现（参数、调用、常数、新建和删除子程序、Modbus 库、换 CPU、扩展模块、PROFINET）、并联真值表与指令模拟、96 个负例。原来基于客户工程的三套测试在 `private/tests/`。
- 新增符号不能用已有符号的地址，包括 I/O 表：本工程 I0.0–I4.3（CPU_输入0–35）和 Q0.0–Q2.7（CPU_输出0–23）都已有名字，要用 Q 点时直接写 `CPU_输出17` 或 `Q2.1`。
- 审计文件里的 `needs_official_compile` 只列还没被官方编译证明过的项。现在 28 种指令、新增符号、改删 MAIN 网络、模块条件、==I/<>I/>=I/<=I/>=B 比较都已证明；仍未证明的有少数地址代码（如 ID 000801、QD 000802），本批 12 种新指令、并联、标题/注释、符号改删、子程序网络改删也已由 NEXT_V1 证明。`cell_types` 只列还没编译过的单元类型，例如 NEXT_V1 没用到的比较组合（DINT ==/<=/>/<、REAL ==/<>/>=/<=、字节 >/<）。
- 编译通过后把对应 `.verification.json` 的 `official_compile_verified` 改为 true。

### 限制

- 给已被调用的子程序加参数时，已有调用须是工具或 Micro/WIN 的标准画法（单独一个调用框，触点在左），否则拒绝、需手动改；STRING 只能做 IN 参数（Micro/WIN 也设不成 IN_OUT/OUT STRING）；MAIN 临时变量绑 CALL 参数时类型须相同；模块复制里 BOOL/REAL 参数仍需要现成模板子程序。
- SET/RESET 的 N 必须为 1；计数器 enable 不支持并联（不写 enable 时各输入可以并联）。
- 不支持中断、跳转/标号、FOR 循环、数据块；系统块只支持换 CPU 型号、加减扩展模块（`hardware`），不支持信号板和其他系统块参数。
- 改删网络时，网络号以外的交叉引用（若有）未知，须编译确认。
- PLC 实机运行未验证（编译通过只说明程序合法，逻辑行为只在离线模拟器里验证过）。
- 官方 Micro/WIN 编译仍需手动；`COM编译探索/smart_com_compile.py` 可作编译前自查。

---

## 底层入口：smart_generate.py（编码配置）

需要命名工具未覆盖的场景（如 BLKMOV_W、整数/双整数/实数加减乘除、按模板网络改地址）时使用。分类配置以客户工程为源，已移到 `private/examples/generate/`（不发布）；`smart_generate.py` 本身仍在 `src/`，可对自己的工程写编码配置。旧章节保留历史背景，以下最新状态优先。

|功能|配置与支持边界|验证|
|---|---|---|
|WORD子程序复制与调用|jobs；名称CP936字节长度与源一致；bindings覆盖全部VW实参|单独及混合生成用户手动编译通过|
|S/R|networks；直接位地址、数量|变体及混合生成通过|
|CTU/CTD/CTUD|独立网络；编号、PV|变体及混合生成通过|
|TON/TOF/TONR|PT常量；时基仍由编号决定|通过|
|I/DI/R加减乘除|保持类型修改V区地址|通过|
|ADD_I常量|IN1使用020401，IN2必须地址|通过；工具拦截IN2常量|
|MOV_B/W/DW/R|直接地址；MOV_R已有070801常量支持real|通过|
|BLKMOV_W|N数量修改|N=1/4/128通过|
|Modbus库|工程里已有库：保留原库数据，可新增调用；没有库：用 `add_library` 加库并指定库存储区起点|已有库的调用已编译通过；新建空工程加库与 Micro/WIN 样本35b 一致；已有子程序、换起点、已有中断程序、没有 PROFINET 表的工程（hw_B_SR60 一系）都已编译通过|
|换CPU/扩展模块|`hardware`：CPU 支持 ST40/ST60/SR30/SR40/SR60；18 种 EM 模块，从 EM0 起连续排列（Micro/WIN 删模块也是连同下面的一起删）；带 PROFINET 的工程可换成 SR30/SR40/SR60/ST60（PN 配置须已点过“生成”；CR 系列不支持 PN）|与 7 个硬件样本、4 个 PN 样本一致；NEW_HW_PN_ST60_V1、NEW_HW_PN_SR30_V1 已编译通过；NEW_HW_MOD_V1、NEW_HW_CPU_V1、NEW_HW_PN_CPU_V1 已编译通过；删模块与样本一致，NEW_HW_DEL_V1 已编译通过|
|改 PROFINET 设置|`profinet`：`{"name": "plc200a1", "ip": "192.168.0.10", "subnet_mask": "255.255.255.0", "gateway": "192.168.0.1", "transfer_address": 1160, "transfer_length": 60}`，各项可省略；`transfer_areas` 可逐个改、增、删传送区（最多 8 个，长 1~128）|与改名、改 IP、改 IP+网关、改子网掩码、改传送区地址、改传送区长度，以及传送区改名、单改长度、删除、新增 I/Q、删后再新增、8 个区共 13 个样本一致；NEW_PN_NAME_V1、NEW_PN_IP_V1、NEW_PN_TRANSFER_V1、NEW_PN_AREAS_V1 已编译通过；改掩码与样本逐字节一致|

### 分类配置与执行

- private/examples/generate/01_copy_subroutine.json：复制客户工程里的参数子程序及调用。
- private/examples/generate/02_math_and_move.json：四则运算和MOV。
- private/examples/generate/03_counters_and_timers.json：计数编号、PV及PT。
- private/examples/generate/04_mixed.json：jobs与networks组合，含S/R。

四份均已实际生成并离线校验，记录见分类配置运行报告.json；用户明确反馈“4个都编译通过了”，四份分类产物均已用户手动官方编译成功，分别保存同名verification.json。原型A1_DIAG_FIXED.smart也已用户手动官方编译成功。

在本目录执行：
```bash
python -X utf8 src/smart_generate.py private/examples/generate/04_mixed.json
```
示例已运行，重跑前改output为新文件名。source/output相对配置目录。通常只改value、bindings、新名称与output，无需查指令号或参数索引；示例已填好这些字段。不要使用python -O，内部校验依赖assert。

jobs使用source_pou/name/template_network/bindings；condition_symbol仅改首个常开触点，须用源工程已有位符号。networks的template_network从1开始；operands每条必须唯一匹配cell_type和index。

|kind|含义|
|---|---|
|address|修改已有直接地址，area须与模板相同；VB/VW/VD按字节，位地址按字节×8+位号，C按编号|
|int|保持type_code修改整数常量|
|real|修改已有070801的有限单精度实数常量|
|replace_int|直接地址换为已有官方常量类型；只用于已验证端口，ADD_I限定IN1/020401|

CLI报错包含网络、指令、参数和原因，无具体网络时标未指定。失败不发布最终工程。网络复制保留未指定指令和接线，不等同于只新增配置中点名的指令。

### 当前验证与限制

A1_DIAG_FIXED.smart：混合生成已用户手动官方编译成功；原错误是POU总数将库内部解析候选误算，现按源声明数加一。A1_ADD_I_IN1_TYPED.smart为分类配置共同基线。A1_UNIFIED_INSTRUCTION_CONFIG、A1_MOV_DW_TOF_TEST、A1_OPERAND_VARIANTS、A1_COUNTER_SR_REAL_VARIANTS、A1_REAL_CONSTANT_BATCH均有人工编译反馈。

audit是生成时快照，后续以同名verification为准。官方编译仍手动；无PLC运行验证。BOOL参数、新参数定义、符号与地址任意互换、自动库存储器分配尚未支持或未验证（指 smart_generate；smart_named 已支持全部参数类型、新参数定义、能流输入，并已官方编译，见顶部“验证状态”）。smart_generate 的子程序名仍须与源名称等长；变长名称请用 smart_named.py。

### 归档

失败版和隔离诊断副本移动到 private/samples/history，不删除；清单记录哈希和旧脚本引用。已编译通过的A1_DIAG_FIXED保留。旧实验脚本如引用归档文件，须按清单调整后重跑。官方样本及推荐配置依赖保留。
