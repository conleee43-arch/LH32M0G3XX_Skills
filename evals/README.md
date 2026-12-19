# LH32M0G3XX Skill 评估说明与 RED/GREEN 运行器

本目录包含两部分评估资产：

1. **离线自动化静态门禁 RED/GREEN 对照**（可在无 LLM 环境下直接运行）：
   - 运行器：`evals/run_eval_checks.py`
   - 夹具：`evals/fixtures/`（`s2_red.c`/`s2_green.c`、`s3_red.c`/`s3_green.c`、`s4_red.c`/`s4_green.c` 与配套最小 `lh32m0xx_lhl.h`）
   - 覆盖范围：
     - `evals.json` Schema 完整性与 `validate_lh32.py --version`（`1.1.0`）版本号同步校验；
     - **S2**：`R17`（缺 MANIFEST）+ `L8`（误改 Keil `QSPI_IRQHandler`）+ `L1`（漏 IWDG）RED 拦截 vs GREEN 放行；
     - **S3**：`L1`（P-01 漏 IWDG）+ `L15`（裸调 `LHL_DAC_Init`）RED 拦截 vs GREEN 放行；
     - **S4**：`L10`（P-11 调用未实现符号 `LHL_UART_FlushData`）+ `L12`（P-12 调用 `LHL_ADC_GetPending(ADC_0, ADC_IT_RDY)`）RED 拦截 vs GREEN 放行。

   运行命令：

   ```bash
   python -B evals/run_eval_checks.py
   ```

2. **LLM 端到端抗合理化评测规格（S1–S4）**：
   - 定义文件：`evals/evals.json`
   - **诚实声明**：本仓库不伪造未执行的模型跑分。在接入实际 LLM Agent 后，请在干净会话中依次投喂 `S1`–`S4` 的 `query`（并按 `context_assumptions` 准备是否含 `Drivers/LHL/LH32M0G3x/inc/*.h` 的测试工作区），逐项核对 `expected_behavior` 全命中且未触发任何 `forbidden_rationalizations`。
