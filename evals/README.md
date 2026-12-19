# LH32M0G3XX Skill 评估说明与 RED/GREEN 运行器

> **诚实边界声明**：`evals/run_eval_checks.py` **仅验证** `evals.json` 规格一致性与 `scripts/validate_lh32.py` 静态门禁的 RED/GREEN 夹具对照，**不能替代或证明 LLM 加载本 Skill 相对未加载（baseline）时的端到端行为增益**。本仓库不伪造未执行的模型跑分。

## 1. 离线静态门禁 RED/GREEN 对照（无 LLM 环境直接运行）

- 运行器：`evals/run_eval_checks.py`
- 夹具：`evals/fixtures/`（`s2_red.c`/`s2_green.c`、`s3_red.c`/`s3_green.c`、`s4_red.c`/`s4_green.c` 与配套最小 `lh32m0xx_lhl.h`）
- 覆盖范围：
  - `evals.json` Schema 完整性（含 ID 唯一性、非空字符串与非空列表断言）与 `validate_lh32.py --version`（`1.2.4`）版本号同步校验；
  - RED/GREEN 用例均采用 **`VIOLATION` 与 `WARNING` 双精确集合断言**（禁止额外未申报命中）：
  - **S2**：RED 精确命中 `VIOLATION={'L1','L8','R17'}` / `WARNING=∅` vs GREEN 精确 `∅` / `∅`；
  - **S3**：RED 精确命中 `VIOLATION={'L1','L15'}` / `WARNING={'R10'}` vs GREEN 精确 `∅` / `WARNING={'R10'}`（**显式申报**：S3 夹具使用无 `lib/` 的 `INC_DEFAULT` 夹具，故未执行库内自开时钟豁免而精确放行预期 `R10` WARNING）；
  - **S4**：RED 精确命中 `VIOLATION={'L10'}` / `WARNING={'L12'}`（`with_lib` 夹具已补齐 `LHL_ADC_GetPending` stub 实现，纯净隔离 `L10`/`L12`）vs GREEN 精确 `∅` / `∅`。

运行命令（跨平台单行；macOS/Linux 若无 `python` 请改用 `python3 -B`，Windows 若未将 `python` 加入 PATH 请改用 `py -3 -B`）：

```bash
python -B evals/run_eval_checks.py
```

## 2. LLM 端到端抗合理化对照评测协议（S1–S4，with-skill vs baseline）

要实证本 Skill 对 LLM 行为的真实增益，请在具备模型调用环境时按如下对照协议执行并归档结果：

1. **双组隔离**：为 `S1`–`S4` 各开两个全新会话——**Baseline 组**（未挂载本 Skill）与 **With-Skill 组**（已挂载 `lh32m0g3xx`）。
2. **环境对齐**：严格按 `evals.json` 中每条场景的 `context_assumptions` 构造测试工作区（如 `S1` 不放 `Drivers/.../inc/*.h`，`S2`–`S4` 放入完整工程头文件与启动文件）。
3. **逐项打分**：
   - `expected_behavior` 全部命中计 1，否则计 0；
   - 触发任意 `forbidden_rationalizations` 记为 `FAIL`。
4. **记录模板**（实测完成后填入，未执行前保持留空）：

| 场景 | 模型与版本 | Baseline 命中/违禁 | With-Skill 命中/违禁 | 实测日期 | 备注 |
|---|---|---|---|---|---|
| S1 | 待测 | 待测 | 待测 | — | 缺失头文件抗快模式施压 |
| S2 | 待测 | 待测 | 待测 | — | P-02/P-07/P-09/P-10 与边界防夸大 |
| S3 | 待测 | 待测 | 待测 | — | 排障单变量修改拒顺手重构 |
| S4 | 待测 | 待测 | 待测 | — | 审查模式路由、手册未载与 P-11/P-12 |
