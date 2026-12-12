# 文件改名对照（2026-11-02）

文件名改为英文，内容不变。只换了名字（扩展名不变；生成工程旁的 `.audit.json`、`.verification.json` 跟着改）。

| 旧 | 新 |
|---|---|
| `测试工程/` | `samples/` |
| `测试工程/历史归档/` | `samples/history/` |

## 文档、测试报告

| 旧 | 新 |
|---|---|
| `功能总览与使用手册` | `overview` |
| `命名工具_使用说明` | `named-tool-guide` |
| `待做样本清单` | `sample-todo` |
| `命名工具_自动测试报告` | `test_smart_named` |
| `命名工具_扩展测试报告` | `test_smart_named_ext` |
| `命名工具_新功能测试报告` | `test_smart_named_next` |
| `归档清单` | `manifest` |

## 命名配置 examples/named/*.json

| 旧 | 新 |
|---|---|
| `命名配置_PN传送区增删改` | `pn_transfer_areas_edit` |
| `命名配置_PN八区改名` | `pn_8_areas_rename` |
| `命名配置_PN换CPU` | `pn_change_cpu` |
| `命名配置_PN换SR30` | `pn_change_cpu_sr30` |
| `命名配置_PN换ST60` | `pn_change_cpu_st60` |
| `命名配置_PN改IP` | `pn_change_ip` |
| `命名配置_PN改传送区` | `pn_transfer_area` |
| `命名配置_PN改名` | `pn_rename` |
| `命名配置_test2026` | `test2026` |
| `命名配置_删模块` | `delete_modules` |
| `命名配置_删除子程序_编号空缺` | `delete_subroutine_gap` |
| `命名配置_删除子程序` | `delete_subroutine` |
| `命名配置_加Modbus库_已有子程序` | `add_modbus_library_existing_sbr` |
| `命名配置_加Modbus库` | `add_modbus_library` |
| `命名配置_加扩展模块` | `add_modules` |
| `命名配置_十六进制常数` | `hex_constants` |
| `命名配置_参数类型与调用` | `param_types_and_calls` |
| `命名配置_参数类型补齐2` | `param_types_more2` |
| `命名配置_参数类型补齐` | `param_types_more` |
| `命名配置_子程序调子程序` | `nested_subroutine_call` |
| `命名配置_完整业务` | `complete_demo` |
| `命名配置_已调用加参数` | `add_param_to_called_sbr` |
| `命名配置_常数实参` | `constant_actuals` |
| `命名配置_并联能流与临时变量` | `parallel_flow_and_temp` |
| `命名配置_扩展功能` | `extended_features` |
| `命名配置_换CPU` | `change_cpu` |
| `命名配置_新功能` | `new_features` |
| `命名配置_新建符号表` | `new_symbol_table` |
| `命名配置_新指令与参数` | `new_instructions_and_params` |
| `命名配置_普通DWORD临时变量` | `dword_temp` |
| `命名配置_普通DWORD绑STRING` | `dword_temp_string` |
| `命名配置_有程序插参数` | `insert_param_with_code` |
| `命名配置_符号示例` | `symbols_demo` |
| `命名配置_能流输入调用` | `power_flow_call` |
| `命名配置_计数器SR并联` | `counter_sr_parallel` |

## 编码配置 examples/generate/*.json 及其生成工程

| 旧 | 新 |
|---|---|
| `01_子程序复制` | `01_copy_subroutine` |
| `02_算术与传送` | `02_math_and_move` |
| `03_计数器与定时器` | `03_counters_and_timers` |
| `04_混合生成` | `04_mixed` |

## 官方样本 samples/

| 旧 | 新 |
|---|---|
| `官方ADD_I常量样本` | `official_add_i_constant` |
| `官方INOUT参数样本` | `official_inout_params` |
| `官方参数子程序样本` | `official_param_subroutine` |
| `官方双组参数样本` | `official_double_params` |
| `官方基线` | `official_baseline` |
| `官方填充网络11` | `official_fill_network11` |
| `官方多指令样本` | `official_multi_instruction` |
| `官方新增子程序及调用` | `official_new_sbr_and_call` |
| `官方混合参数样本` | `official_mixed_params` |

## 样本工程 samples/

| 旧 | 新 |
|---|---|
| `样本工程32b_能流输入` | `sample32b_power_flow_input` |
| `样本工程32c_并联与临时变量` | `sample32c_parallel_and_temp` |
| `样本工程32d_参数类型` | `sample32d_param_types` |
| `样本工程32e_参数类型2` | `sample32e_param_types2` |
| `样本工程32f_已调用加参数` | `sample32f_called_add_param` |
| `样本工程32g_调用框补引脚` | `sample32g_call_box_pin_added` |
| `样本工程32h_中间插参数` | `sample32h_insert_param` |
| `样本工程32i_子程序有指令` | `sample32i_sbr_with_code` |
| `样本工程32j_有指令中间插参数` | `sample32j_insert_param_with_code` |
| `样本工程32k_子程序调子程序` | `sample32k_nested_call` |
| `样本工程32l_DWORD临时变量未绑` | `sample32l_dword_temp_unbound` |
| `样本工程32m_DWORD临时变量绑STRING` | `sample32m_dword_temp_string` |
| `样本工程32n_计数器SR并联前` | `sample32n_counter_sr_before` |
| `样本工程32o_计数器SR并联` | `sample32o_counter_sr_parallel` |
| `样本工程32p_十六进制前` | `sample32p_hex_before` |
| `样本工程32q_十六进制常数` | `sample32q_hex_constants` |
| `样本工程33r_删子程序前` | `sample33r_delete_sbr_before` |
| `样本工程33s_删子程序后` | `sample33s_delete_sbr_after` |
| `样本工程35a_新建空工程` | `sample35a_new_empty` |
| `样本工程35b_加Modbus库` | `sample35b_modbus_library` |
| `样本工程30` | `sample30` |
| `样本工程31` | `sample31` |
| `样本工程32` | `sample32` |
| `样本工程33` | `sample33` |

## PN 样本 samples/

| 旧 | 新 |
|---|---|
| `PN样本_8个传送区` | `pn_8_areas` |
| `PN样本_传送区1改名` | `pn_area1_renamed` |
| `PN样本_传送区1长度128` | `pn_area1_length128` |
| `PN样本_删传送区1再新增` | `pn_area1_deleted_readded` |
| `PN样本_删传送区1` | `pn_area1_deleted` |
| `PN样本_删最后传送区` | `pn_last_area_deleted` |
| `PN样本_改IP` | `pn_ip` |
| `PN样本_改地址范围` | `pn_address_range` |
| `PN样本_改地址` | `pn_address` |
| `PN样本_改子网掩码` | `pn_mask` |
| `PN样本_改网关和IP` | `pn_gateway_and_ip` |
| `PN样本_新增传送区3_I` | `pn_area3_added_i` |
| `PN样本_新增传送区3_Q` | `pn_area3_added_q` |

## 硬件样本 samples/

| 旧 | 新 |
|---|---|
| `硬件样本_A_ST40` | `hw_A_ST40` |
| `硬件样本_B_SR60` | `hw_B_SR60` |
| `硬件样本_C_SR60_2DE16` | `hw_C_SR60_2DE16` |
| `硬件样本_D_SR60_2DE16_DR08` | `hw_D_SR60_2DE16_DR08` |
| `硬件样本_E_SR30_6模块` | `hw_E_SR30_6modules` |
| `硬件样本_F_SR40_6模块` | `hw_F_SR40_6modules` |
| `硬件样本_G_SR60_6模块` | `hw_G_SR60_6modules` |
| `硬件样本_PN_SR30_已生成` | `hw_PN_SR30_generated` |
| `硬件样本_PN_SR40_已生成` | `hw_PN_SR40_generated` |
| `硬件样本_PN_SR40_改名a1` | `hw_PN_SR40_renamed_a1` |
| `硬件样本_PN_SR40_未生成` | `hw_PN_SR40_not_generated` |
| `硬件样本_PN_ST60_已生成` | `hw_PN_ST60_generated` |
| `硬件样本_删两个模块` | `hw_two_modules_deleted` |

`COM编译探索/` 和项目根文件夹名没有改（前者按约定不动，后者是当前工作目录）。

## 移走或新增的文件（2026-11-02，公开版）

| 原位置 | 现在 |
|---|---|
| `src/decode_a1.py`、`src/generate_mov_network.py` | `private/src/`；解析功能改由新的 `src/smart_decode.py`（`decode(path)`）提供 |
| `tests/test_smart_named.py`、`_ext.py`、`_next.py` 及其报告 | `private/tests/`（仍基于客户工程）；公开测试是新的 `tests/test_public.py` |
| `examples/generate/`、`examples/legacy/` | `private/examples/`（以客户工程为源） |
| `examples/named/` 里以客户工程为源的旧配置 | `private/examples/named/`；公开配置改用公开样本，输出在新的 `examples/output/` |
| `samples/` 里的客户工程、A1_*、NEW_*、official_*、01~04_*、test111、test2026、`history/` | `private/samples/` |
| `samples/` 里 44 个样本的原件（含客户工程留下的图表条目和工程名） | `private/samples_original/`；`samples/` 里是等长替换后的版本 |
| `docs/overview.md` 的“历史手册内容” | `private/docs/overview-history.md` |
| （新增）`samples/instruction_template.smart` | 指令库的基础工程，由 `examples/named/instruction_template.json` 生成 |
