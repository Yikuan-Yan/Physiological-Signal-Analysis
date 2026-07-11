# Physiological Signal Analysis
## 技术 Review 与完整整改执行计划

| 字段 | 内容 |
|---|---|
| 审查对象 | `Physiological-Signal-Analysis-no-data-1d5125c.zip` |
| Source commit | `1d5125cd5890d93e5f3a83c43be052b414049522` |
| 审查日期 | 2026-07-10 |
| Review decision | **Request changes** |
| 当前 release 状态 | **Blocked** |
| 总目标 | 恢复 scientific validity、run-level provenance、可复现性与 release integrity |

> 本文中，**MUST** 表示 release-blocking 要求；**SHOULD** 表示强烈建议；**MAY** 表示可选扩展。

## 导航

- [1. 结论与立即行动](#1-结论与立即行动)
- [2. 审查范围与复现边界](#2-审查范围与复现边界)
- [3. 详细 Review](#3-详细-review)
- [5. 整改治理规则](#5-整改治理规则)
- [6. 目标架构与依赖关系](#6-目标架构与依赖关系)
- [8. WS0：证据冻结与 provenance](#8-ws0证据冻结与-provenance)
- [9. WS1：RR topology 与 time-domain HRV](#9-ws1rr-topology-与-time-domain-hrv)
- [10. WS2：frequency-domain HRV](#10-ws2frequency-domain-hrv)
- [11. WS3：Sleep-EDF benchmark](#11-ws3sleep-edf-benchmark)
- [12. WS4：YASA runtime](#12-ws4yasa-runtime)
- [13. WS5：MIT-BIH PSG](#13-ws5mit-bih-psg)
- [14. WS6：CLI、config、manifest 与 packaging](#14-ws6cliconfigmanifest-与-packaging)
- [15. WS7：CI 与 release gates](#15-ws7ci-与-release-gates)
- [17. Pull Request 顺序](#17-pull-request-顺序)
- [18. GitHub issue backlog](#18-github-issue-backlog)
- [19. Command runbook](#19-command-runbook)

---

# 1. 结论与立即行动

## 1.1 总体判断

**当前版本不应作为正式 quantitative baseline 或 release artifact 发布。**

项目具备较好的 research engineering 基础：config-driven execution、reference annotation benchmark、record-level summary、tracked intermediate artifacts、failure visibility 和明确的 non-diagnostic boundary。主要风险并不在 code style，而在 scientific computation contract 与 provenance contract。

当前结果必须分层处理：

| 模块 | Review 状态 | 当前处置 |
|---|---|---|
| R-peak detection benchmark | Conditional pass | 可保留，但需补 effective sample tolerance 与 detector error → HRV 传播分析 |
| HRV time-domain | **Fail** | 立即 quarantine；修复 adjacency 后重算 |
| HRV frequency-domain | **Fail** | 立即 quarantine；建立 gap/duration policy 后重算 |
| Artifact sensitivity | **Fail** | 废止当前 RR-value repair；改为 beat-level topology repair 或 conservative censoring |
| Sleep-EDF/YASA benchmark | Major revision | 结果仅为 provisional；重建 metadata、window、baseline、statistics、runtime 与 run identity |
| MIT-BIH PSG | Exploratory only | 仅可称为 exploratory proxy；修复 epoch alignment、whole-night QC 与字段语义 |
| CLI/config/package | Major revision | 修复 optional dependency、path resolution、schema 与 no-data contract |
| `hrv-core-v0.1.0` release | **Fail** | checksum 与 offline reproducibility 不成立；必须重建 |

## 1.2 第一批立即执行事项

按以下顺序执行，不应并行跳过依赖：

1. 创建 `remediation/p0-scientific-validity` branch，记录 reviewed commit、archive hash、环境和 baseline test log。
2. 将现有 HRV derived artifacts 移入 checksum-preserving quarantine，并标记 `invalidated`。
3. 将现有 Sleep-EDF/YASA artifacts 标记为 `provisional`；将 MIT-BIH artifacts 标记为 `exploratory_proxy`。
4. 恢复 no-data 包中的 `data/manifests/`、frozen selections 和 schemas。
5. 实现 immutable `run_id`、resolved config hash、input manifest hash 与 mixed-run rejection。
6. 修复 RR topology、RMSSD/pNN50 adjacency 和 pNN50 unit，先用 synthetic tests 证明正确。
7. 修复 frequency gap/duration policy；通过 scientific gates 后再重跑 HRV。
8. 修复 Sleep-EDF participant ID、evaluation window、baseline 与 participant-level statistics。
9. 建立 warning-free、deterministic、model-hash-bound 的 YASA worker，再进行完整 rerun。
10. 修复 MIT absolute epoch、whole-record QC 与 proxy naming。
11. 所有 P0 gates 通过后，构建 atomic、cross-platform 可验证的 release archive。

**在第 11 步完成前，不应创建新 release tag。**

---

# 2. 审查范围与复现边界

## 2.1 覆盖范围

本次审查覆盖：

- `src/physio_signal_lab/`
- `configs/`
- `tests/`
- tracked CSV/JSON results
- generated reports 和 figures
- `releases/hrv-core-v0.1.0/`
- `README.md`
- `WORK_GUIDE.md`
- repository structure 与已有 internal review 文档

## 2.2 可执行检查

静态编译检查通过：

```bash
python -m compileall -q src
```

由于 review 环境缺少完整 runtime dependencies，且上传包不含 raw data，测试收集时使用了仅用于 import collection 的临时 `wfdb` stub。观察到：

```text
62 passed
2 failed
6 skipped
```

两项失败均来自：

```text
FileNotFoundError: data/manifests/fantasia.csv
```

这不是 numerical assertion failure，而是 packaging/reproducibility contract 断裂。no-data 包可以删除 raw recordings，但不能删除：

- manifests；
- frozen record selections；
- expected filenames；
- acquisition metadata；
- upstream references；
- checksum evidence；
- schema version。

否则默认 CLI、report test 与 input provenance 都无法成立。

## 2.3 审查边界

因为 raw recordings 不在上传包内，且未完成 dependency-resolved full rerun，本文不声称独立复现了全部 numerical outputs。本文确认的是：

1. 可从代码直接证明的 algorithmic defects；
2. 可从 tracked artifacts 直接量化的结果影响；
3. reports/results/release 之间的 provenance inconsistency；
4. 可落地为 tests 和 acceptance gates 的整改方案。

---

# 3. 详细 Review

## 3.1 Artifact repair 在错误的抽象层工作

相关实现：

```text
src/physio_signal_lab/evaluation/artifacts.py:258-268
src/physio_signal_lab/evaluation/artifacts.py:288-322
```

当前 `interpolate_flagged_intervals` 在 missed/extra beat 已经改变 RR interval 数目后，对 RR values 做 interpolation，并将整个 repaired sequence 全局 rescale 到原始总时长：

```python
repaired = flagged_interpolate(corrupted.intervals_ms, corrupted.invalid_mask)
repaired = repaired * (corrupted.reference_span_ms / repaired_sum)
```

该方法无法恢复 beat topology，而且会修改未受污染的 intervals。

以稳定节律为例：

\[
RR=(1000,1000,1000,1000)\ \mathrm{ms}.
\]

若发生 missed beat，正确的事件结构是两个相邻 intervals 合并成一个长 interval。修复必须在 beat timestamp 层插入 missing beat，或保守地 censor 该区域。当前方法可能将三个 remaining intervals 重缩放为：

\[
RR_{\mathrm{repaired}}\approx(1333,1333,1333)\ \mathrm{ms},
\]

相当于把 60 bpm 改成约 45 bpm。extra beat 情况会产生反向偏差。

**结论：当前 artifact sensitivity 结果失效。**

整改必须二选一：

### 方案 A：beat-level topology repair，推荐

- missed beat：插入 beat timestamp；
- extra beat：删除额外 beat，并恢复相邻 interval topology；
- jitter：在 bounded rule 下修正 timestamp；
- unaffected beats/intervals 保持不变；
- 输出 source indices 与 transformation log。

### 方案 B：conservative censoring

- 不生成 synthetic beat；
- 标记受影响 interval 及其 successive-pair neighborhood；
- downstream 仅使用 contiguous valid segments；
- 报告 excluded duration 与 usable coverage。

**禁止继续使用 global rescaling。**

---

## 3.2 RMSSD 与 pNN50 跨 excluded interval 形成伪 successive pair

相关实现：

```text
src/physio_signal_lab/features/rr_nn.py:91-116
src/physio_signal_lab/features/hrv_time.py:24-39
```

当前流程先执行：

\[
NN=RR[\mathrm{is\_nn}],
\]

再对 compacted array 计算：

\[
\Delta NN_i=NN_{i+1}-NN_i.
\]

若中间 interval 被排除，左右两个原本不相邻的 RR intervals 会成为 compacted array 中的相邻项。RMSSD 与 pNN50 因而使用了物理上不存在的 successive difference。

正确 pair mask 应保留原始 interval identity：

\[
A_i=\mathbf{1}\left[
\mathrm{is\_nn}_i\land\mathrm{is\_nn}_{i+1}
\land(k_{i+1}=k_i+1)
\right],
\]

其中 \(k_i\) 为原始 `interval_index`。于是：

\[
\mathrm{RMSSD}=
\sqrt{
\frac{\sum_i A_i(NN_{i+1}-NN_i)^2}
{\sum_i A_i}
}.
\]

对 tracked outputs 的独立审计结果：

- 总窗口：977；
- 含伪 successive pair 的窗口：**324**；
- 伪 successive pairs：**1,644**；
- 单窗口 RMSSD 最大绝对差：约 **43.26 ms**；
- 单窗口 pNN50 fraction 最大绝对差：约 **0.061**；
- 40 个 record 中 **16 个** record-level median 改变；
- 最大 record-level RMSSD median shift：约 **−9.15 ms**。

全局 median 变化不大不能证明实现正确，因为正负误差可以抵消。

**整改要求：**

- 保留 `interval_index`、`left_beat_index`、`right_beat_index`；
- `mean_nn`/`sdnn` 使用 valid individual intervals；
- `rmssd`/`pnn50` 只使用 true consecutive valid pairs；
- 输出 `n_nn_intervals` 与 `n_successive_nn_pairs`。

---

## 3.3 Frequency-domain HRV 静默跨 gap interpolation

相关实现：

```text
src/physio_signal_lab/features/rr_nn.py:119-158
src/physio_signal_lab/features/hrv_frequency.py:71-102
src/physio_signal_lab/features/hrv_frequency.py:132-174
```

当前 pipeline 删除 non-NN intervals 后，将剩余 samples 传给：

```python
uniform_y = np.interp(uniform_t, t, y)
```

任何被删除的 interval run 都会成为一段 linear bridge。输出没有暴露：

- bridge/gap 数量；
- max gap；
- imputed duration；
- valid coverage；
- selected continuous duration；
- invalid reason。

tracked outputs 的独立审计结果：

- 977 个窗口中，969 个通过当前 Welch validity gate；
- 其中 **323 个** accepted windows 跨越 excluded gap；
- 共约 **1,642 个** gap runs；
- 跨越约 **3,751 个**原始 intervals；
- 最大 bridge 约 **10.98 s**；
- 33 个 accepted windows duration < 240 s；
- 9 个 accepted windows duration < 60 s；
- 最短 accepted window 约 **32.85 s**。

使用保守条件：

```text
duration >= 240 s
and
no excluded gap
```

仅剩 618 个窗口，且两个 record 完全没有合格窗口。这说明主要问题不是 cutoff，而是缺失明确的 missing-data policy。

**推荐 primary policy：**

1. 按原始 interval adjacency 切分 contiguous NN segments；
2. 选择最长 segment；
3. 要求该 segment 满足 minimum duration；
4. Welch 与 Lomb–Scargle 使用同一 segment；
5. segment 内允许明示的均匀 interpolation；
6. 不跨 excluded interval；
7. 无合格 segment 时返回 invalid，而不是 fallback 到 bridging。

此方案牺牲一部分数据，但解释最清楚。multi-segment aggregation 可作为后续独立验证的方法，不应与初次修复混在一起。

---

## 3.4 pNN50 unit 语义不明确

相关实现：

```text
src/physio_signal_lab/features/hrv_time.py:14
src/physio_signal_lab/features/hrv_time.py:35
src/physio_signal_lab/features/hrv_time.py:48
```

当前返回的是 \([0,1]\) fraction，但字段名为 `pnn50`，报告可能被读作百分数。

必须改为以下之一：

```text
pnn50_fraction = 0.113
```

或：

```text
pnn50_pct = 11.3
```

建议 canonical machine-readable field 使用 `pnn50_fraction`，report 额外渲染：

```text
pNN50 (%) = 100 * pnn50_fraction
```

legacy `pnn50` 必须通过 schema version 明确其单位，否则拒绝读取。

---

## 3.5 HRV report gate 只验证文件存在，不验证科学正确性

相关实现：

```text
src/physio_signal_lab/reporting.py:108-178
```

现有 gates 主要检查：

- row count；
- columns；
- artifact categories；
- 至少存在 frequency value；
- uncertainty table 有行。

但没有检查：

- beat topology 是否守恒；
- false successive pair 是否为零；
- gap bridging burden；
- minimum duration；
- result/config/code hash 一致性；
- artifact freshness；
- mixed run IDs；
- synthetic corruption 是否恢复 ground truth。

`No diagnostic or personal baseline claims` 当前是 hardcoded pass，不是 evidence-backed validation。

**整改要求：** report builder 必须读取 machine-readable `validation.json`，且 scientific invariant 未验证时 fail closed。

---

## 3.6 Sleep-EDF headline evaluation 被 full-record WAKE 主导

tracked 20-record output 约包含：

```text
54,587 epochs × 30 s = 454.9 h
平均 22.7 h / record
WAKE = 68.5%
```

full-record pooled metrics：

| Metric | Full record |
|---|---:|
| Accuracy | 0.823 |
| Balanced accuracy | 0.722 |
| Macro-F1 | 0.658 |
| Cohen’s kappa | 0.676 |

采用 post-hoc sensitivity crop：从 first non-WAKE 到 last non-WAKE，并向两端各扩展 30 min，得到：

| Metric | Full record | Reference-trim sensitivity |
|---|---:|---:|
| Epochs | 54,587 | 20,626 |
| Pooled accuracy | 0.823 | 0.747 |
| Pooled balanced accuracy | 0.722 | 0.693 |
| Pooled macro-F1 | 0.658 | 0.677 |
| Pooled kappa | 0.676 | 0.653 |

accuracy 明显下降，说明 `0.823` 很大程度上由长 WAKE 区间支持。macro-F1 因 class balance 变化而行为不同。

最终 benchmark 必须分开：

1. **Primary sleep-opportunity evaluation**：使用预先声明且尽可能独立于 stage labels 的 window；
2. **Secondary full-record evaluation**：明确称为 day-night staging；
3. **Reference-label-informed trim**：只作为 sensitivity analysis，不作为 deployment-realistic primary result。

必须先检查是否有 lights-off/lights-on 或等价 external boundaries。primary model input window 不得静默使用 ground-truth stage labels 决定。

---

## 3.7 Sleep benchmark 缺 participant-level uncertainty

当前主要输出为 per-record 与 pooled epoch metrics，没有 headline participant-level confidence interval。同一 participant 内 epochs 强相关，naive epoch bootstrap 会虚高 precision。

已有 sensitivity analysis 约为：

```text
participant-mean accuracy  ≈ 0.741
95% participant bootstrap  ≈ 0.704–0.774

participant-mean macro-F1  ≈ 0.654
95% participant bootstrap  ≈ 0.610–0.694
```

整改要求：

- participant 为 primary resampling unit；
- 多 night participant 使用 hierarchical bootstrap；
- seed、CI method、resample count 写入 config；
- pooled epoch metrics 只能作为补充，不作为 uncertainty unit。

---

## 3.8 Stage-specific performance 被 overall accuracy 掩盖

full-record stage F1 约为：

| Stage | F1 |
|---|---:|
| WAKE | 0.910 |
| N1 | **0.353** |
| N2 | 0.763 |
| N3 | 0.732 |
| REM | **0.534** |

因此 `82.3% accuracy` 不能代表完整 sleep-stage performance。

必须增加：

- stage precision、recall、F1、support；
- normalized confusion matrix；
- per-participant distribution；
- stable vs transition epochs；
- confidence histogram；
- accuracy/macro-F1 vs retained coverage；
- calibration summary；
- low-confidence abstention analysis。

YASA probabilities 已被保存，应转化为 selective prediction 与 calibration evidence，而不是仅作为中间文件存在。

---

## 3.9 Majority baseline 使用 evaluation labels

相关实现：

```text
src/physio_signal_lab/evaluation/sleep_staging.py:241-269
```

`global_majority_stage_predictions` 从全部 evaluation ground truth 选 majority class；`per_record_majority_oracle_predictions` 直接从每个被评估 record 的真值分布选 majority class。

前者 target-aware，后者是明确的 oracle。

primary baselines 应改为：

- `always_wake`；
- 在 independent development cohort 上冻结的 majority；
- leave-one-participant-out majority；
- 可选的 frozen empirical-prior random baseline。

oracle baseline 可以保留在 appendix，但必须命名为 `oracle`，且不得进入 headline comparison。

---

## 3.10 Sleep-EDF participant ID 解析错误

相关实现：

```text
src/physio_signal_lab/io/sleep_edf.py:14-49
configs/sleep_edf/default.yaml
```

当前 regex 将 `SC`/`ST` 后三位整体解析为 `subject_id`，得到 `400`、`401` 等。对 Sleep Cassette 命名，首位属于 series，后两位才是 subject number。

这会破坏：

- participant grouping；
- demographic join；
- night pairing；
- bootstrap unit；
- 与官方 filename 的 traceability。

parser 应拆分为：

```text
cohort_code
series_id
subject_id
night_id
recording_id
kind
original_filename
```

需要提供 legacy ID → corrected ID migration table。

---

## 3.11 YASA model 在 unsupported scikit-learn version 下加载

tracked runtime profile 中 20/20 records 均出现 `InconsistentVersionWarning`：serialized estimator 来自 scikit-learn 0.24.2，当前环境使用 1.9.0。`pyproject.toml` 又要求 `scikit-learn>=1.9.0`。

这不直接证明每个 prediction 错误，但说明 runtime contract 不成立。当前 YASA outputs 必须保持 `provisional`。

两条可接受路线：

### Route A：isolated model-compatible worker，优先

- 单独 environment/container；
- 使用与 model artifact 兼容的 runtime；
- main pipeline 通过 versioned file schema 与 worker 交互；
- warning 视为 hard failure；
- 保存 model hash 与 environment hash。

### Route B：current-runtime model rebuild

- 在当前支持环境重训或重新导出；
- 对固定 validation set 比较 labels、probabilities、calibration；
- 验证等价性或明确新模型是新 baseline。

初始整改应先做 Route A，减少同时改变 model 与 evaluation 的变量数量。

---

## 3.12 当前 YASA 配置不是 full demographic model

worker 传入 EEG、EOG、EMG，但没有 age/sex。结果必须精确命名，例如：

```text
YASA 3-channel, no-demographics configuration
```

不得直接与 feature set 不同的 published full-model headline 比较。

若后续加入 demographics，必须：

- 先修 participant ID；
- 验证 metadata join；
- 定义 missing demographic policy；
- 使用独立 model/config name。

---

## 3.13 Sleep reports 存在 mixed-run artifact

`reports/sleep_edf/twenty_record_benchmark.md` 仍写着 YASA staging 未请求，但 repository 同时存在 YASA predictions、probabilities、metrics 和 runtime profile。

说明 report 和 results 没有绑定 immutable run identity，旧输出与新输出可在共享路径共存。

每次 run 必须写入：

```text
runs/<run_id>/
  run_manifest.json
  config_source.yaml
  config_resolved.yaml
  input_manifest.csv
  validation.json
  logs/
  results/
  reports/
  figures/
```

report builder 应拒绝：

- mixed `run_id`；
- mixed config hash；
- mixed code commit；
- mixed input manifest hash；
- stale artifact。

---

## 3.14 MIT-BIH `epoch_index` 不是 absolute epoch index

相关实现：

```text
src/physio_signal_lab/mit_bih_psg.py:169-216
```

当前 `epoch_index` 来自 annotation enumeration，而 `onset_seconds` 来自实际 annotation sample。首个 annotation 不在 t=0 的 records 会产生坐标错位。

已观察到：

| Record | 首个 annotation onset |
|---|---:|
| `slp14` | 180 s |
| `slp16` | 780 s |
| `slp37` | 60 s |
| `slp59` | 660 s |
| `slp61` | 600 s |

例如 `slp16` 首个 30 s annotation 应位于 absolute epoch 26，但被赋值为 `epoch_index=0`，后续 signal join 最多可偏移约 13 min。

必须保留：

```text
annotation_sequence_index
absolute_epoch_index
onset_sample
onset_seconds
epoch_duration_seconds
grid_alignment_error_seconds
```

并在超出 grid tolerance 时 fail/flag。

---

## 3.15 MIT channel QC 只看 recording 开头

当前 `channel_quality` 使用起始 sample window 作为 whole-record readiness。无法发现：

- late dropout；
- intermittent flatline；
- clipping；
- reconnection；
- long missing block；
- 后半夜 dynamic range collapse。

whole-record QC 必须输出：

```text
valid_fraction
missing_fraction
flatline_fraction
clipped_fraction
longest_dropout_seconds
dynamic_range_quantiles
window_count
qc_status
qc_reason
```

start/25%/50%/75%/end stratified sampling 可以保留为 fast preflight，但不得称为 full-night QC。

---

## 3.16 Respiratory event burden 被过度解释为 clinical severity

当前 annotation token count/hour 被映射为 `minimal/mild/moderate/severe`。这些字段类似 AHI diagnostic categories，但实现没有验证：

- event definition；
- event duration；
- desaturation/arousal criteria；
- event merge；
- sleep-time denominator；
- source annotation taxonomy。

必须改名为：

```text
annotation_event_burden_per_hour_proxy
```

删除 clinical-style severity labels。若需要内部 bins，只能使用：

```text
low_proxy_burden
mid_proxy_burden
high_proxy_burden
```

并明确无 diagnostic interpretation。

---

## 3.17 SpO₂ 分析仍是 heuristic proxy

当前流程通过 value range 猜测 scaling，使用 rolling baseline 与 threshold rule。缺少：

- channel unit/scaling contract；
- complete recovery/refractory/merge rules；
- artifact-aware denominator；
- validated total sleep time；
- manual implementation validation。

所有未验证字段必须带 `_proxy`。需要增加：

- explicit scaling provenance；
- plausible-range mask；
- dropout/flatline/clipping masks；
- valid coverage；
- versioned event rules；
- threshold sensitivity；
- stratified manual review subset。

---

## 3.18 Optional sleep dependencies 在 CLI 顶层导入

相关位置：

```text
src/physio_signal_lab/cli.py
src/physio_signal_lab/evaluation/sleep_staging.py
pyproject.toml
```

core-only install 可能在执行 `physio-signal-lab --help` 前就因 sleep optional dependencies 缺失而失败。

必须使用 subcommand-level lazy import。以下命令应在不安装 sleep extra 时通过：

```bash
uv sync --frozen --extra dev
uv run physio-signal-lab --help
```

sleep command 在 core-only 环境下应返回清楚的 missing-extra message，而不是 import traceback。

---

## 3.19 Relative path 依赖 current working directory

config path helper 基本只执行 `Path(value).expanduser()`。同一 config 在 repository root、parent directory、installed console script 下行为可能不同。

建议唯一规则：

- YAML 中 relative path 相对该 YAML 文件解析；
- absolute path 保持不变；
- resolved paths 写入 `config_resolved.yaml`；
- source config path/hash 写入 run manifest。

---

## 3.20 Release checksum 受 newline normalization 影响

重新计算 `releases/hrv-core-v0.1.0/` 中部分文件 hash 后发现：expected hash 与当前 LF bytes 不匹配，但与对应 CRLF bytes 匹配。说明 hash 生成后文件被 newline normalization 修改。

release integrity 必须定义在 immutable archive bytes 上：

1. text canonicalize 为 LF；
2. 写入 temporary directory；
3. 计算 internal file hashes；
4. 创建 archive；
5. 计算 archive hash；
6. Linux/Windows runner 解包验证；
7. 只发布 archive 与 archive hash。

---

## 3.21 Release bundle 不是 offline-reproducible bundle

当前 bundle 有 config、manifest、report、environment，但缺完整 source archive 与 lockfile payload。

正式 release 必须包含或以可验证的 immutable reference 提供：

```text
source archive
pyproject.toml
uv.lock
resolved config
input manifest
model artifact manifests
machine-readable results
reports and figures
environment metadata
verification script
```

仅记录 source commit/hash 不等于接收者可以离线重建。

---

## 3.22 Release build 非 atomic

若中途失败，当前逻辑可能留下看似完整的 partial release directory。

必须改为：

```text
releases/.tmp-<run_id>/
```

完成全部 write、hash、validation、archive verification 后再 atomic rename。失败必须清理 temporary directory。

---

## 3.23 Config 与 manifest validation 过浅

当前缺少：

- required-field schema；
- schema version；
- unknown-field rejection；
- semantic bounds；
- cross-field validation；
- 明确的 manifest state machine。

manifest 必须区分：

```text
local_observed_sha256
upstream_expected_sha256
upstream_hash_source
verified_against_upstream
verification_status
```

“本地计算过 hash”不等于“已与 upstream 独立 checksum 验证”。

---

## 3.24 Preflight rerun 可能擦除 checksum

existing Sleep-EDF file 返回 `local_observed_sha256`，但 `sha256` 为空。重新生成 selection/manifest 时可能把已有 checksum 变回空值。

应按 stable file identity merge：

- 任何 existing file 都重新计算 local observed hash；
- upstream expected hash 独立保存；
- upstream verification status 保留或带 reason 显式失效；
- 不允许空字段覆盖已知 evidence。

---

## 3.25 CI 与 coverage 未保护 critical scientific paths

当前没有完整覆盖：

- core-only install；
- all-extras install；
- Python matrix；
- model warning gate；
- synthetic scientific invariants；
- mini end-to-end fixtures；
- cross-platform release verification；
- artifact freshness；
- mixed run prevention。

现有 executable subset coverage 约 48%，critical orchestration/report paths 较弱。

整改必须同时提高 coverage 与 invariant tests。coverage 本身不能替代科学断言。

---

# 4. 应保留的优点

整改不应破坏以下设计：

1. **Reference-annotation benchmark**：R-peak 评估基于 annotations，而不是自洽 detector output。
2. **Per-record metrics**：避免只报 pooled score。
3. **RR exclusion reasons**：已有 `is_nn` 与 `exclusion_reason`，可直接扩展为正确 adjacency logic。
4. **Welch/Lomb 区分**：没有将不同 estimator 的 output 简单当作完全等价单位。
5. **Failure visibility**：MIT-BIH reports 会显示 unavailable/artifact-review 状态。
6. **Non-diagnostic boundary**：文档意识较好；现在需要让 machine-readable schema 与之匹配。
7. **Audit surface**：tracked CSV、figures、reports 和 configs 足以支持 before/after comparison。

因此推荐 targeted remediation，而不是 rewrite。

---

# 5. 整改治理规则

## 5.1 Non-negotiable rules

1. invalidated outputs **MUST NOT** 原地覆盖。
2. algorithm changes 与 full-data rerun **SHOULD** 分开 PR。
3. 每个 artifact 必须属于唯一 immutable `run_id`。
4. 每个 PR 必须说明其修改的 scientific invariant 与证明该 invariant 的 tests。
5. P0 未完成前不开发新 feature。
6. provenance 或 scientific validation 缺失时，report 必须 fail closed。
7. 未验证 clinical-like metric 必须明确命名为 proxy。
8. serialized model compatibility warning 必须视为 failure。
9. 任何 numerical change 必须能追溯到 exact code/config/input/run。

## 5.2 Branch policy

```bash
git switch -c remediation/p0-scientific-validity
```

建议使用以下 branch/PR 粒度：

```text
remediation/provenance-foundation
remediation/hrv-topology
remediation/hrv-frequency
remediation/sleep-evaluation
remediation/yasa-runtime
remediation/mit-alignment-qc
remediation/package-release
```

## 5.3 Quarantine policy

不要删除历史文件。移动或复制到：

```text
results/quarantined/<legacy_run_id>/
reports/quarantined/<legacy_run_id>/
releases/quarantined/<legacy_release_id>/
```

每个目录增加：

```json
{
  "status": "invalidated",
  "reason_codes": [
    "hrv_false_successive_pairs",
    "frequency_gap_interpolation",
    "artifact_topology_repair"
  ],
  "source_commit": "1d5125cd5890d93e5f3a83c43be052b414049522",
  "superseded_by_run_id": null
}
```

Sleep legacy status 使用 `provisional`；MIT legacy status 使用 `exploratory_proxy`。

---

# 6. 目标架构与依赖关系

## 6.1 目标目录结构

```text
configs/
  hrv/
  sleep_edf/
  mit_bih_psg/
data/
  manifests/
  selections/
  schemas/
environments/
  core/
  yasa_worker/
runs/
  <run_id>/
    run_manifest.json
    config_source.yaml
    config_resolved.yaml
    input_manifest.csv
    validation.json
    logs/
    results/
    reports/
    figures/
results/
  quarantined/
reports/
  quarantined/
releases/
  quarantined/
schemas/
  config/
  manifest/
  run_manifest/
  results/
tests/
  unit/
  integration/
  fixtures/
  scientific_invariants/
```

## 6.2 依赖图

```mermaid
flowchart TD
    A[WS0 冻结证据与建立 run provenance] --> B[WS1 修复 RR topology 与 time-domain HRV]
    A --> C[WS3 修复 Sleep-EDF metadata 与 evaluation contract]
    A --> D[WS5 修复 MIT epoch/QC/proxy schema]
    A --> E[WS6 修复 CLI/config/manifest/package]
    B --> F[WS2 修复 frequency HRV 与 artifact experiment]
    C --> G[WS4 建立 warning-free YASA worker]
    E --> H[WS7 CI 与 release pipeline]
    F --> I[HRV full rerun]
    G --> J[Sleep-EDF full rerun]
    D --> K[MIT exploratory rerun]
    I --> L[WS8 final reports 与 release candidate]
    J --> L
    K --> L
    H --> L
```

full YASA rerun 必须等待 WS3 和 WS4；HRV rerun 必须等待 WS1 和 WS2；release candidate 必须等待全部 P0 streams。

---

# 7. Workstream 总览

| Workstream | 范围 | Priority | Exit condition |
|---|---|---:|---|
| WS0 | evidence freeze、quarantine、run identity、no-data metadata | P0 | 历史证据不丢失；新 run provenance 完整 |
| WS1 | RR topology、artifact repair、RMSSD/pNN50 adjacency | P0 | synthetic topology/adjacency invariants 全通过 |
| WS2 | frequency gap/duration policy、HRV rerun | P0 | accepted window 不跨 invalid gap |
| WS3 | Sleep IDs、window、baseline、participant statistics | P0 | protocol non-leaking 且 participant-aware |
| WS4 | YASA model/runtime compatibility | P0 | warning-free deterministic worker |
| WS5 | MIT epoch、whole-night QC、proxy semantics | P1 | alignment 正确，输出明确为 exploratory proxy |
| WS6 | CLI、config、manifest、paths、packaging | P0 | core-only CLI 可用，schemas/paths deterministic |
| WS7 | CI、integration fixtures、release integrity | P0 | platform/warning/provenance/archive gates 全通过 |
| WS8 | full rerun、comparison、docs、release | P0 | verified outputs 正式 supersede legacy artifacts |

---

# 8. WS0：证据冻结与 provenance

## WS0-01：记录 remediation baseline

### 目标

建立不可变起点，使后续每个变化都可审计。

### 实施步骤

- 记录 commit、dirty state、archive hash、Python、OS、dependency lock hash。
- 运行 compile、tests、CLI help、package inspection。
- 将 stdout/stderr 保存到 `runs/<baseline_run_id>/logs/`。
- 即使 command 失败，也写入 structured status 与 reason code。

### 命令

```bash
sha256sum Physiological-Signal-Analysis-no-data-1d5125c.zip

git rev-parse HEAD
git status --porcelain=v1

uv sync --frozen --extra dev
uv run python -m compileall -q src
uv run pytest -q --junitxml=runs/<baseline_run_id>/logs/pytest.xml
uv run physio-signal-lab --help
```

### 产物

```text
runs/<baseline_run_id>/run_manifest.json
runs/<baseline_run_id>/validation.json
runs/<baseline_run_id>/logs/pytest.xml
runs/<baseline_run_id>/logs/environment.txt
```

### 验收

- baseline 创建后不可修改；
- 所有失败有 reason code；
- archive、commit、lockfile 均有 hash。

---

## WS0-02：Quarantine legacy artifacts

### 实施步骤

- HRV `window_metrics`、frequency、artifact sensitivity、reports、release 标记 `invalidated`。
- Sleep YASA predictions/metrics 标记 `provisional`。
- MIT outputs 标记 `exploratory_proxy`。
- 增加 top-level `ARTIFACT_STATUS.md` 与 `artifact_status.json`。

### 验收

- 默认 report path 不再读取 invalidated files；
- legacy 文件 checksum 与 reviewed snapshot 一致；
- 每个 artifact 有 status、reason、source commit、supersession field。

---

## WS0-03：实现 immutable `run_id`

### 推荐格式

```text
<UTC timestamp>-<short commit>-<config hash prefix>-<dataset tag>
```

示例：

```text
20260710T210500Z-1d5125c-a8c42d1-hrv-fantasia
```

### `run_manifest.json` 必需字段

```json
{
  "schema_version": "1.0",
  "run_id": "...",
  "created_at_utc": "...",
  "command": ["physio-signal-lab", "run-ecg-core", "..."],
  "code_commit": "...",
  "code_dirty": false,
  "source_archive_sha256": "...",
  "config_source_path": "...",
  "config_source_sha256": "...",
  "config_resolved_sha256": "...",
  "input_manifest_sha256": "...",
  "dependency_lock_sha256": "...",
  "python_version": "...",
  "platform": "...",
  "model_artifacts": [],
  "result_artifacts": [],
  "validation_status": "pending"
}
```

### 验收

- 每个 generated row 含 `run_id`，或位于明确 run-scoped path；
- mixed-run inputs 无法 build report；
- report rebuild 只发现同一 run directory 内 artifacts；
- dirty code run 被明确标记，不能进入正式 release。

---

## WS0-04：恢复 no-data package contract

### no-data 包 MUST 包含

- `data/manifests/*.csv`；
- frozen selections；
- dataset identifier/source URL；
- expected filenames；
- expected bytes/checksum evidence（若已知）；
- schema versions；
- data materialization instructions。

### 设计要求

raw files 缺失应返回：

```text
status = missing_raw_data
```

而不是因 manifest 本身被删除而抛 `FileNotFoundError`。

### 验收

- 不依赖 raw data 的全部 tests 可运行；
- report tests 使用 committed miniature fixtures；
- `validate-data` 区分 structural manifest validity 与 local raw-data availability。

---

# 9. WS1：RR topology 与 time-domain HRV

## WS1-01：建立 topology-preserving data model

### 推荐字段

Beat table：

```text
record_id
beat_index
peak_sample
peak_time_s
annotation_symbol
is_reference_normal
source
```

Interval table：

```text
record_id
interval_index
left_beat_index
right_beat_index
start_sample
end_sample
start_time_s
end_time_s
rr_ms
is_nn
exclusion_reason
correction_flag
source_interval_indices
```

### Invariants

- `peak_time_s` 严格递增；
- native interval 满足 `right_beat_index = left_beat_index + 1`；
- `rr_ms > 0`；
- interval endpoints 与 beat table 一致；
- correction 后每个 synthetic/repaired interval 可追溯到 source indices。

### 验收

- filter/window/groupby 不丢失原始 indices；
- duplicate/non-monotonic beats fail validation；
- schema 有 version 与 unit metadata。

---

## WS1-02：将 artifact injection 移到 beat timestamps

### 推荐接口

```python
inject_missed_beats(beats, rate, rng) -> CorruptedBeats
inject_extra_beats(beats, rate, rng) -> CorruptedBeats
inject_timestamp_jitter(beats, rate, jitter_ms, rng) -> CorruptedBeats
inject_ectopic_pattern(beats, rate, shift_fraction, rng) -> CorruptedBeats
```

### 输出必须包含

```text
corrupted_beats
injected_event_table
affected_original_beat_indices
affected_time_ranges
reference_span_s
seed
```

### 测试

- missed beat 精确减少 beat count；
- extra beat 精确增加 beat count；
- jitter 后 timestamps 仍严格递增；
- fixed seed 完全 deterministic；
- adjacent injected events 有明确 collision policy。

---

## WS1-03：实现两套显式 correction strategy

### Strategy A：beat-level topology repair

- missed beat：基于 local timing model 插入 beat；
- extra beat：删除识别出的 extra beat；
- jitter：在上限内修正；
- ectopic：单独 policy，不与 missed/extra 混为一类；
- 输出 `correction_method`、`correction_reason`、source indices。

### Strategy B：conservative censoring

- 不创造 beat；
- invalidate 受影响 intervals；
- invalidate 其左右 successive-pair boundary；
- downstream 仅使用 contiguous valid segments。

### Hard invariant

**Unchanged region 必须保持 numerically unchanged。**

禁止：

```text
global rescaling
sequence-wide normalization to restore span
compressing intervals and pretending adjacency remains valid
```

### 验收

- stable synthetic case 下 Strategy A 可恢复原 topology；
- Strategy B 不创建任何新 adjacency；
- unaffected intervals 在 tolerance 内逐项相等；
- correction provenance 完整。

---

## WS1-04：实现 adjacency-aware time-domain metrics

### 推荐接口

```python
def successive_nn_pair_mask(intervals: pd.DataFrame) -> np.ndarray:
    ...

def time_domain_hrv_from_intervals(intervals: pd.DataFrame) -> TimeDomainHrv:
    ...
```

### Metric contract

- `mean_nn_ms`：valid individual NN intervals；
- `sdnn_ms`：valid individual NN intervals；
- `rmssd_ms`：true consecutive NN pairs；
- `pnn50_fraction`：true consecutive NN pairs；
- `n_nn_intervals`：individual count；
- `n_successive_nn_pairs`：pair count。

### 测试案例

1. all-valid sequence；
2. valid-invalid-valid；
3. two-invalid run；
4. invalid at window start/end；
5. all invalid；
6. only one valid pair；
7. non-consecutive original indices；
8. filtered row order scrambled 后排序恢复；
9. repaired interval carrying source indices。

### 验收

- false successive pair count = 0；
- all-valid input 与旧实现数值一致；
- insufficient pairs 返回 NaN + reason，而不是静默给 misleading zero。

---

## WS1-05：修复 pNN50 schema

### 修改

- `pnn50` → `pnn50_fraction`；
- report 增加 `pNN50 (%)`；
- legacy reader 依据 schema version 显式迁移；
- 所有 plots、CSV、report tables 同步修改。

### 验收

- `0.25` fraction 渲染为 `25.0%`；
- machine output 有 unit metadata；
- 不存在 fraction 值被标成 `%` 的情况。

---

## WS1-06：新增 scientific-invariant tests

新增：

```text
tests/scientific_invariants/test_rr_topology.py
tests/scientific_invariants/test_time_domain_adjacency.py
```

至少覆盖：

```text
stable 1000 ms sequence
single missed beat
two separated missed beats
single extra beat
timestamp jitter within/beyond bound
ectopic short-long pair
invalid interval between valid intervals
invalid run
window boundary invalidity
all-invalid input
fixed-seed determinism
```

Mandatory assertions：

```text
unaffected intervals unchanged
beat count change correct
repair claims match restored topology
zero false successive pair
no global rescaling
complete correction provenance
```

---

# 10. WS2：frequency-domain HRV

## WS2-01：定义 frequency-window QC contract

每个 window 必须输出：

```text
nominal_window_start_s
nominal_window_end_s
nominal_window_duration_s
observed_start_s
observed_end_s
observed_duration_s
total_intervals
nn_intervals
nn_coverage_fraction
gap_count
max_gap_s
excluded_duration_proxy_s
contiguous_segment_count
longest_segment_duration_s
selected_segment_start_s
selected_segment_end_s
selected_segment_duration_s
frequency_valid
frequency_invalid_reason
frequency_policy_version
```

推荐 config：

```yaml
frequency:
  policy_version: "2.0"
  segment_policy: longest_contiguous_nn
  min_selected_segment_duration_s: 240.0
  min_nn_intervals: 150
  max_bridge_gap_s: 0.0
  interpolation_hz: 4.0
  nperseg_seconds: 120.0
  lf_band_hz: [0.04, 0.15]
  hf_band_hz: [0.15, 0.40]
```

阈值可调整，但必须 versioned、hashed、reported，并有 sensitivity analysis。

---

## WS2-02：按原始 adjacency 切 contiguous segments

### 推荐接口

```python
def contiguous_nn_segments(intervals: pd.DataFrame) -> list[pd.DataFrame]:
    ...
```

出现以下任一条件时开启新 segment：

- 当前或相邻 interval invalid；
- `interval_index` 不连续；
- timestamp 非单调；
- temporal discontinuity 超过 config；
- correction policy 明确要求 boundary。

### 验收

- gap 必然切分 segment；
- segment 内无 excluded interval；
- duration/index range 可复现；
- longest-segment selection deterministic。

---

## WS2-03：Welch 与 Lomb 使用同一 selected segment

Primary analysis：

- 选择一个 valid contiguous segment；
- 两种 estimator 使用相同 segment metadata；
- Welch 仅在该 segment 内做 uniform interpolation；
- Lomb 使用 native irregular timestamps；
- 不跨 gap；
- 无合格 segment 时 invalid。

### 验收

- `selected_segment_start_s/end_s` 对 Welch/Lomb 完全一致；
- primary output 中 accepted bridged gap 数量为 0；
- 不存在 silent fallback；
- invalid reason 可区分 duration、interval count、timestamp、gap、power denominator。

---

## WS2-04：Frequency tests 与 numerical sanity checks

### 必测边界

- duration 正好等于 threshold；
- 略低于 threshold；
- 单个 internal gap；
- 长 gap；
- 多 segments；
- duplicate timestamps；
- non-monotonic timestamps；
- short final window；
- HF power 为零或接近零；
- known LF/HF synthetic tachogram。

### 必测 invariants

- integrated powers 非负；
- synthetic dominant band 判断正确；
- time translation 不改变 spectrum；
- row permutation + sort 后结果一致；
- frequency resolution 不足时不得 accept；
- no gap bridging。

新增：

```text
tests/scientific_invariants/test_frequency_gap_policy.py
```

---

## WS2-05：重写 artifact-sensitivity experiment

每条 scenario 至少记录：

```text
artifact_type
artifact_rate
seed
repair_or_censor_strategy
beat_count_before
beat_count_after_corruption
beat_count_after_correction
interval_count_before
interval_count_after
usable_coverage
repair_success_status
metric_bias
metric_absolute_error
metric_relative_error
```

Strategy A 与 Strategy B 分开报告。只有明确恢复 topology 的 case 才可称为 repaired-to-reference comparison。

### 验收

- no-artifact scenario 指标严格保持；
- correctly repaired missed/extra cases 恢复 reference；
- censoring 通过 reduced coverage 体现代价；
- fixed seed 可完全重现 scenario。

---

## WS2-06：加强 HRV report gates

Hard gates：

```text
false_successive_pair_count == 0
accepted_bridged_gap_count == 0
all accepted windows meet duration policy
all results have run_id/config hash
artifact repair topology invariants pass
pNN50 schema unambiguous
report inputs share one run
```

report 增加 validity flow：

```text
nominal windows
windows with enough intervals
windows with contiguous segment
windows meeting duration threshold
valid Welch windows
valid Lomb windows
records with >=1 valid window
```

---

## WS2-07：受控重跑 HRV

### 重跑前

```bash
uv sync --frozen --extra dev
uv run python -m compileall -q src
uv run pytest -q tests/unit tests/scientific_invariants
```

### 数据 validation

```bash
uv run physio-signal-lab validate-data \
  --manifest data/manifests/fantasia.csv
```

### Full run

```bash
uv run physio-signal-lab run-ecg-core \
  --config configs/hrv/core.yaml
```

输出必须只写入 `runs/<new_run_id>/`。

### 必须生成的 before/after comparison

- old/new valid window counts；
- old/new record-level medians；
- removed false pair distribution；
- gap burden distribution；
- records losing all valid frequency windows；
- artifact strategy bias before/after；
- 每个 material numerical change 的 exact cause。

---

# 11. WS3：Sleep-EDF benchmark

## WS3-01：修复 filename parsing 与 participant identity

### 实施

parser 输出：

```text
cohort_code
series_id
subject_id
night_id
recording_id
kind
original_filename
```

### Migration

- 重建 selection tables；
- 更新 participant grouping；
- 更新 demographic join key；
- 更新 reports/figures labels；
- 生成 legacy ID → corrected ID mapping；
- legacy ID 标记 deprecated。

### Tests

- PSG/Hypnogram pairing；
- same subject two nights；
- round-trip filename components；
- malformed filename fail closed；
- participant bootstrap grouping 正确。

### 验收

- human participant IDs 不再为 `400–419`；
- same participant nights 聚合在一起；
- source filename 始终保留。

---

## WS3-02：建立 evaluation-window hierarchy

实现明确 mode：

```text
full_record
external_sleep_opportunity
reference_trim_30m_sensitivity
```

优先级：

1. `external_sleep_opportunity`：有 lights-off/lights-on 或独立 boundary 时作为 primary；
2. 若没有 external boundary，预注册一个 non-label-derived operational window；
3. `reference_trim_30m_sensitivity` 仅作为 label-informed sensitivity；
4. `full_record` 作为 secondary day-night analysis。

每次 run 保存：

```text
window_source
window_start_epoch
window_end_epoch
window_start_s
window_end_s
window_duration_s
is_label_informed
```

### 必做 sensitivity

固定 subset 比较：

- full-record inference 后 crop evaluation；
- cropped-input inference 后 evaluation。

YASA rolling/normalization features 可能依赖 input extent，不能假设两者等价。

---

## WS3-03：替换 target-aware baselines

实现：

```text
always_wake
frozen_development_majority
leave_one_participant_out_majority
```

保留：

```text
per_record_majority_oracle
```

但只能进入 diagnostic appendix。

### 验收

- primary baseline 不读取 evaluated participant labels；
- 保存 fit cohort、split、seed、baseline version；
- oracle 无法进入 headline table。

---

## WS3-04：participant-level aggregation 与 bootstrap

### 必需 outputs

```text
per_record_metrics.csv
per_participant_metrics.csv
pooled_epoch_metrics.csv
participant_bootstrap_ci.csv
stage_metrics.csv
confusion_matrix_counts.csv
confusion_matrix_normalized.csv
```

### Bootstrap contract

- participant-level resampling；
- multi-night 时 hierarchical resampling；
- fixed seed；
- CI method documented；
- headline 禁止 epoch-IID bootstrap。

### Tests

- synthetic clustered data；
- one participant/multiple nights；
- missing stage support；
- fixed seed determinism；
- participant count 与 record count 分开报告。

---

## WS3-05：stage、transition、confidence 与 calibration analysis

必须增加：

- per-stage precision/recall/F1/support；
- macro-F1、balanced accuracy、kappa；
- normalized confusion matrix；
- stable epochs vs transition-neighborhood epochs；
- per-participant distribution；
- confidence histogram；
- accuracy/macro-F1 vs retained coverage；
- class-wise calibration；
- low-confidence abstention。

transition neighborhood 例如 reference transition 前后 1 epoch，必须写入 config。

### 验收

- 五个 canonical stages 始终出现在 schema 中；
- support=0 时行为明确；
- pooled 与 participant-mean metrics 不混写；
- probabilities 与 labels 来自同一 `run_id`。

---

## WS3-06：versioned label mapping

建立：

```text
source_label
canonical_label
included
exclusion_reason
mapping_version
```

### 验收

- unknown source label fail closed；
- excluded labels 被计数并报告；
- stage 3/4 → N3 mapping 显式 versioned；
- reference 与 prediction 共享 canonical vocabulary。

---

# 12. WS4：YASA runtime

## WS4-01：Inventory exact model artifact

必须记录：

```text
model path
model SHA-256
serializer type
embedded training/runtime metadata
YASA version
scikit-learn version from warning
feature/channel configuration
```

写入：

```text
environments/yasa_worker/model_manifest.json
```

**Stop gate：无法识别并 hash exact model artifact 时，不得进行 quantitative rerun。**

---

## WS4-02：隔离 YASA worker environment

推荐架构：

```text
main project
  -> versioned inference request
  -> isolated YASA worker/container
  -> versioned predictions/probabilities response
  -> schema/hash validation
```

Request fields：

```text
run_id
record_id
PSG path/hash
channel mapping
window mode
optional demographics
model artifact hash
```

Response fields：

```text
run_id
record_id
epoch_index
predicted_stage
class probabilities
confidence
worker environment hash
model artifact hash
warnings
```

worker 遇到 `InconsistentVersionWarning` 必须 non-zero exit。

---

## WS4-03：Warning-free smoke test

至少选择两个 channel/stage distribution 不同的 records。

Hard gates：

- 无 model-version warning；
- repeated run labels/probabilities deterministic；
- epoch count 与 input/window contract 一致；
- probability row sum 在 tolerance 内为 1；
- class columns 完整；
- model/environment hash 完整；
- failure 返回 structured error。

全部通过后才允许 20-record rerun。

---

## WS4-04：明确 demographic configuration

run/model name 必须包含：

```text
yasa_3ch_no_demographics
yasa_3ch_age_sex
```

若加入 age/sex：

- 修复 IDs 后再 join；
- missing demographics 有明确 policy；
- 不同 feature set 不共享同一 model label；
- comparison report 说明 input difference。

---

## WS4-05：Full rerun 与 legacy comparison

新 run 产物：

```text
predictions.parquet
probabilities.parquet
runtime_profile.csv
warnings.json
per_record_metrics.csv
per_participant_metrics.csv
bootstrap_ci.csv
calibration.csv
report.md
```

comparison 必须包含：

- changed epoch label fraction；
- probability distribution shift；
- per-stage metric change；
- participant-level metric change；
- window-definition effect；
- runtime/failure profile；
- legacy compatibility warning 是否 materially affected conclusions。

---

# 13. WS5：MIT-BIH PSG

## WS5-01：分离 annotation order 与 absolute epoch

实现：

```python
absolute_epoch_index = round(onset_seconds / epoch_duration_seconds)
grid_alignment_error_seconds = (
    onset_seconds - absolute_epoch_index * epoch_duration_seconds
)
```

### Migration

- legacy `epoch_index` → `annotation_sequence_index`；
- 新增 `absolute_epoch_index`；
- 更新 joins、plots、event tables、reports；
- 保存 old/new figure name mapping。

### 验收

- non-zero-onset records 映射正确；
- grid error 超 tolerance 时 flag/fail；
- deprecated field 不可被新 join 静默使用；
- known shifted records 有 regression tests。

---

## WS5-02：实现 whole-record channel QC

推荐 config：

```yaml
channel_qc:
  window_seconds: 60
  step_seconds: 60
  flatline_tolerance: ...
  clipping_rule: ...
  plausible_ranges: ...
  max_missing_fraction: ...
```

输出 per-window QC 与 record summary。

### 必测 fixtures

- 开头正常、后半夜 dropout；
- intermittent flatline；
- clipping block；
- reconnection；
- stable clean signal；
- near-constant low dynamic range。

### 验收

- late dropout 被检测；
- start-good/later-bad 不再被标为 globally ready；
- summary 可追溯到 window rows；
- thresholds 与 units 在 resolved config 中。

---

## WS5-03：Respiratory schema proxy migration

建议字段：

```text
respiratory_event_count
annotation_event_burden_per_hour_proxy
proxy_denominator_hours
proxy_burden_bin
proxy_limitations
```

删除/迁移：

```text
mild
moderate
severe
screen_positive
clinical_priority
```

除非后续单独建立 validated clinical module。

### 验收

- CSV/report 字段一致；
- 无 proxy 被描述为 diagnosis/severity；
- denominator 与 inclusion criteria 显式。

---

## WS5-04：Formalize SpO₂ scaling 与 artifact masks

实施顺序：

1. 读取 channel metadata/unit；
2. 应用 explicit scaling rule；
3. 生成 plausible-value、dropout、flatline、clipping masks；
4. 只在 valid samples 上计算 denominator，并报告 coverage；
5. 实现 versioned threshold/duration/recovery/refractory/merge rules；
6. 在外部/manual validation 前保留 `_proxy` 后缀。

### 验收

- scaling source 可追溯；
- ambiguous scaling 返回 review-required；
- invalid samples 不进入 denominator；
- event merge/recovery tests 完整。

---

## WS5-05：建立 manual implementation-validation subset

分层选择：

- clean oxygen record；
- high artifact burden；
- non-zero annotation onset；
- high/low event burden；
- scaling ambiguity。

每个 review window 保存：

```text
raw trace
scaled trace
artifact mask
candidate events
annotation tokens
review decision
reviewer notes
```

该 subset 用于验证 alignment、scaling、mask 与 event bookkeeping，不应称为 clinical validation。

---

# 14. WS6：CLI、config、manifest 与 packaging

## WS6-01：Subcommand-level lazy imports

重构 `src/physio_signal_lab/cli.py`：

- core imports 保持轻量；
- sleep/MIT optional modules 在对应 command function 内 import；
- missing extra 返回 actionable error。

### Tests

```text
core-only: CLI help passes
core-only: HRV command imports pass
core-only: sleep command gives missing-extra message
sleep install: sleep smoke command passes
```

---

## WS6-02：Config-relative path resolution

config loader 返回：

```text
parsed config
source config path
source directory
resolved config
```

规则：relative path 相对 config file；absolute path 不变。

### Tests

- repository root；
- parent directory；
- unrelated CWD；
- installed console script；
- symlinked config；
- absolute path。

### 验收

所有情形解析到同一 canonical paths。

---

## WS6-03：Versioned typed config schemas

可使用 Pydantic、JSON Schema 或 dataclass + explicit validators。

必须验证：

- required fields；
- unknown fields；
- numeric bounds；
- non-empty lists；
- band ordering/overlap；
- duration/window consistency；
- mutually exclusive modes；
- output path containment；
- schema version。

error message 必须包含 exact field path 与 offending value。

---

## WS6-04：Manifest state machine

推荐状态：

```text
declared
missing
present_unverified
present_local_hash
verified_upstream
checksum_mismatch
invalid_metadata
```

禁止继续用单个 `sha256` 字段表达多个含义。

### 验收

- preflight rerun 不擦除 hash；
- checksum mismatch 不会被静默降级；
- no-data manifest structurally valid；
- report 区分 manifest validity 与 raw-data availability。

---

## WS6-05：Output schema versioning

每个 CSV/Parquet/JSON 必须包含或引用：

```text
schema_version
run_id
created_at_utc
config_hash
input_manifest_hash
```

大型 row-level artifacts 建议迁移到 Parquet：

- RR intervals；
- artifact scenarios；
- YASA probabilities；
- per-window QC。

保留小型 CSV summaries 供人工检查。

---

## WS6-06：Atomic release archive builder

推荐结构：

```text
physio-signal-lab-<version>/
  SOURCE_COMMIT
  source.tar.gz
  pyproject.toml
  uv.lock
  config/
  manifests/
  schemas/
  environment/
  model_manifests/
  results/
  reports/
  figures/
  checksums.sha256
  verify_release.py
```

Build flow：

```text
create temporary directory
copy canonical files
normalize text to LF
compute file hashes
run internal verification
create archive
compute archive hash
unpack and verify
atomic rename/publish
cleanup temporary directory
```

---

# 15. WS7：CI 与 release gates

## 15.1 CI matrix

| Job | Environment | 必须执行 |
|---|---|---|
| `core-py311` | Python 3.11, core + dev | compile、CLI help、unit、HRV invariants |
| `core-py312` | Python 3.12, core + dev | 同上 |
| `core-py313` | Python 3.13, core + dev | 同上；不要求 unsupported sleep extra |
| `sleep-main` | supported sleep runtime | parser、schema、benchmark fixture、bootstrap |
| `yasa-worker` | isolated runtime | warning-free deterministic smoke test |
| `lint-type` | canonical Python | lint、format check、type check |
| `integration-mini` | miniature fixtures | HRV/Sleep/MIT mini pipelines |
| `release-linux` | Linux | build、unpack、verify |
| `release-windows` | Windows | unpack、verify same archive |
| `artifact-freshness` | canonical | run/config/input hash consistency |

## 15.2 Warning policy

以下 warning 必须升级为 failure：

```text
InconsistentVersionWarning
unknown sleep-stage label
schema migration warning without allowlist
non-monotonic timestamp
checksum mismatch
mixed run_id
```

其他 numerical warnings 必须按 type/record 汇总。不得无 reason suppression。

## 15.3 Coverage policy

建议初始 gate：

- overall line coverage ≥ 80%；
- critical scientific modules ≥ 90%；
- modified module coverage 不下降；
- scientific invariants 有 direct assertions。

Critical modules：

```text
features/hrv_time.py
features/hrv_frequency.py
features/rr_nn.py
evaluation/artifacts.py
evaluation/sleep_staging.py
io/sleep_edf.py
mit_bih_psg.py
release.py
reporting.py
```

## 15.4 P0 release acceptance checklist

```text
[ ] no-data archive 含 manifests、selections、schemas
[ ] core-only install 可执行 `physio-signal-lab --help`
[ ] frozen dependency install 在声明环境通过
[ ] unit/integration suites 全通过
[ ] missed-beat synthetic case 可正确 repair 或明确 censor
[ ] extra-beat synthetic case 可正确 repair 或明确 censor
[ ] correction 不改变 unaffected intervals
[ ] RMSSD/pNN50 false successive pair count = 0
[ ] pNN50 unit 在 schema/report 中明确
[ ] primary frequency accepted windows 不跨 excluded interval
[ ] 所有 accepted frequency windows 满足 duration policy
[ ] frequency outputs 暴露 coverage/gaps/invalid reasons
[ ] artifact experiments 保存 topology 与 coverage
[ ] Sleep participant IDs 正确
[ ] Sleep primary window 预声明且 non-leaking
[ ] primary baselines 不读取 evaluation labels
[ ] headline uncertainty 为 participant-level
[ ] stage/confidence/calibration metrics 完整
[ ] YASA smoke test warning-free 且 deterministic
[ ] YASA model/environment hashes 完整
[ ] report/metrics/probabilities/figures 同一 run_id
[ ] MIT sequence index 与 absolute epoch 分离
[ ] MIT whole-record QC 能检测 late dropout fixture
[ ] MIT respiratory/oxygen fields 明确为 proxy
[ ] config/manifest schemas 拒绝 invalid/unknown fields
[ ] preflight rerun 保留 checksum evidence
[ ] release build atomic
[ ] release archive 含 source 与 uv.lock
[ ] Linux/Windows 解包验证通过
[ ] historical invalidated artifacts 保持可追溯
```

---

# 16. WS8：受控重跑、对比与最终报告

## 16.1 Full-data regeneration 顺序

1. HRV R-peak 与 interval inventory。
2. HRV topology/time-domain invariant validation。
3. HRV frequency analysis。
4. HRV report 与 legacy comparison。
5. Sleep metadata/window preflight。
6. YASA worker smoke test。
7. Full Sleep-EDF inference/evaluation。
8. MIT epoch/QC/proxy rerun。
9. Cross-module provenance validation。
10. Release candidate build。
11. Linux/Windows archive verification。

上游 validation 为 `fail` 时，下游不得继续。

## 16.2 Final reports

```text
reports/hrv_method_validation.md
reports/hrv_result_comparison.md
reports/sleep_edf_benchmark.md
reports/yasa_runtime_validation.md
reports/mit_bih_psg_exploratory_proxy.md
reports/release_verification.md
reports/final_review_response.md
```

`final_review_response.md` 对每个 finding 必须列出：

- original defect；
- code change；
- test evidence；
- numerical impact；
- residual limitation；
- run/artifact ID；
- status：open / mitigated / closed。

## 16.3 Numerical change-control

| Result | Legacy value | Corrected value | Exact change driver | Expected? | Evidence |
|---|---:|---:|---|---|---|
| 示例：RMSSD median | ... | ... | adjacency correction | Yes/No | run IDs |
| 示例：valid frequency windows | ... | ... | contiguous duration gate | Yes/No | validation flow |
| 示例：Sleep accuracy | ... | ... | window/runtime/ID correction | Yes/No | benchmark report |

不得用“pipeline update”解释 numerical shift。必须指出是 adjacency、gap exclusion、window、runtime、participant grouping 或 schema migration。

## 16.4 Release disposition

允许三种结果：

- **Release approved**：全部 P0 gates 通过；剩余 P1/P2 明确记录。
- **Method release only**：代码与 synthetic validation 通过，但缺 full-data rerun；不得包含新的 quantitative dataset claim。
- **Release blocked**：任一 scientific invariant、model compatibility、provenance 或 archive integrity gate 失败。

默认 fail closed。

---

# 17. Pull Request 顺序

| PR | Scope | 不应包含 |
|---|---|---|
| PR-01 | baseline、quarantine metadata、no-data manifests | algorithm change |
| PR-02 | run ID、run manifest、resolved config、freshness checks | full-data rerun |
| PR-03 | RR topology model 与 beat-level artifact injection | frequency changes |
| PR-04 | adjacency-aware RMSSD/pNN50 与 unit migration | Sleep changes |
| PR-05 | contiguous frequency policy 与 tests | result regeneration |
| PR-06 | HRV report gates 与 HRV rerun | Sleep/MIT work |
| PR-07 | Sleep parser、IDs、label mapping、windows | YASA full rerun |
| PR-08 | baselines、participant bootstrap、stage/calibration metrics | runtime environment changes |
| PR-09 | isolated YASA worker 与 smoke test | full benchmark report |
| PR-10 | Sleep full rerun 与 comparison | MIT changes |
| PR-11 | MIT absolute epochs、whole-record QC、proxy schema | release builder |
| PR-12 | lazy imports、typed configs、manifest state machine | scientific algorithm changes |
| PR-13 | atomic release builder 与 cross-platform verification | new features |
| PR-14 | final synthesis、release candidate、review closure | unreviewed code changes |

每个 PR description 固定包含：

```text
Problem
Scientific/engineering risk
Implementation
Schema changes
Tests
Backward compatibility
Artifacts affected
Rollback plan
Acceptance checklist
```

---

# 18. GitHub issue backlog

## P0：Release blockers

- `[P0][PROV-001] Freeze reviewed artifacts and add quarantine status metadata`
- `[P0][PROV-002] Implement immutable run_id and run_manifest schema`
- `[P0][DATA-001] Restore manifests and selections to the no-data package`
- `[P0][HRV-001] Introduce topology-preserving beat and RR interval schemas`
- `[P0][HRV-002] Move missed/extra beat injection to beat timestamps`
- `[P0][HRV-003] Replace global RR rescaling with topology repair or censoring`
- `[P0][HRV-004] Compute RMSSD and pNN50 only on true successive NN pairs`
- `[P0][HRV-005] Rename and unit-tag pNN50 output`
- `[P0][HRV-006] Add contiguous NN segment extraction for frequency HRV`
- `[P0][HRV-007] Add explicit frequency duration/gap validity policy`
- `[P0][HRV-008] Replace artifact-presence gates with scientific-invariant gates`
- `[P0][SLEEP-001] Correct Sleep-EDF participant and night parsing`
- `[P0][SLEEP-002] Define primary and sensitivity evaluation windows`
- `[P0][SLEEP-003] Remove target-aware majority baselines from headline results`
- `[P0][SLEEP-004] Add participant-level and hierarchical bootstrap intervals`
- `[P0][SLEEP-005] Add stage, transition, calibration, and abstention analyses`
- `[P0][YASA-001] Inventory and hash the serialized YASA model artifact`
- `[P0][YASA-002] Build isolated warning-free YASA inference environment`
- `[P0][YASA-003] Add deterministic multi-record YASA smoke test`
- `[P0][CLI-001] Make optional sleep imports lazy`
- `[P0][CFG-001] Resolve config-relative paths deterministically`
- `[P0][CFG-002] Add versioned typed config schemas`
- `[P0][MAN-001] Implement manifest verification state machine`
- `[P0][REL-001] Build releases atomically with canonical LF bytes`
- `[P0][REL-002] Include source archive and uv.lock in release bundle`
- `[P0][REL-003] Verify release archive on Linux and Windows`
- `[P0][CI-001] Add core, sleep, worker, integration, and release CI matrix`
- `[P0][CI-002] Fail on model compatibility and mixed-run warnings`

## P1：Scientific hardening

- `[P1][MIT-001] Separate annotation_sequence_index and absolute_epoch_index`
- `[P1][MIT-002] Implement whole-record channel QC`
- `[P1][MIT-003] Rename respiratory burden and severity outputs as proxies`
- `[P1][MIT-004] Formalize SpO2 scaling, masks, and event rules`
- `[P1][MIT-005] Create a manually reviewed implementation-validation subset`
- `[P1][HRV-009] Quantify R-peak detector error propagation into HRV`
- `[P1][SLEEP-006] Compare full-record inference with cropped-input inference`
- `[P1][DATA-002] Add upstream checksum provenance where available`
- `[P1][SCHEMA-001] Migrate large row-level CSV artifacts to Parquet`

## P2：Maintainability 与扩展

- `[P2][ARCH-001] Split oversized MIT-BIH orchestration module by responsibility`
- `[P2][ARCH-002] Separate report rendering from validation logic`
- `[P2][DOC-001] Generate schema documentation from source definitions`
- `[P2][PERF-001] Add cached content-addressed intermediate artifacts`
- `[P2][SLEEP-007] Evaluate additional independent sleep-staging baselines`
- `[P2][HRV-010] Validate multi-segment spectral aggregation as a secondary method`

---

# 19. Command runbook

完成 WS0/WS6 后，所有命令应自动写入 run-scoped paths。以下为目标执行顺序。

## 19.1 Core environment

```bash
uv sync --frozen --extra dev
uv run python -m compileall -q src
uv run physio-signal-lab --help
uv run pytest -q
```

## 19.2 HRV scientific-invariant tests

```bash
uv run pytest -q \
  tests/scientific_invariants/test_rr_topology.py \
  tests/scientific_invariants/test_time_domain_adjacency.py \
  tests/scientific_invariants/test_frequency_gap_policy.py
```

## 19.3 HRV preflight 与 run

```bash
uv run physio-signal-lab validate-data \
  --manifest data/manifests/fantasia.csv

uv run physio-signal-lab inventory-fantasia \
  --config configs/hrv/core.yaml \
  --records f1y01 \
  --out runs/<smoke_run_id>/results/fantasia_inventory.csv

uv run physio-signal-lab run-ecg-core \
  --config configs/hrv/core.yaml
```

## 19.4 Sleep-EDF preflight

```bash
uv run physio-signal-lab run-sleep-edf-preflight \
  --config configs/sleep_edf/default.yaml

uv run physio-signal-lab download-sleep-edf \
  --config configs/sleep_edf/default.yaml

uv run physio-signal-lab validate-sleep-edf \
  --config configs/sleep_edf/default.yaml
```

## 19.5 Sleep smoke benchmark

```bash
uv run physio-signal-lab run-sleep-edf-pilot-benchmark \
  --config configs/sleep_edf/default.yaml \
  --records <record_a>,<record_b> \
  --output-prefix smoke
```

full command 必须解析或显式提供：

```text
window mode
model configuration name
model hash
worker environment hash
participant bootstrap seed
run_id
```

## 19.6 MIT-BIH preflight 与 run

```bash
uv run physio-signal-lab download-mit-bih-psg \
  --config configs/mit_bih_psg/default.yaml

uv run physio-signal-lab validate-mit-bih-psg \
  --config configs/mit_bih_psg/default.yaml

uv run physio-signal-lab run-mit-bih-psg-respiratory-pilot \
  --config configs/mit_bih_psg/default.yaml \
  --output-prefix all_record
```

最终 command/report name 应明确包含 `pilot` 或 `proxy`，不得产生 clinical production 语义。

## 19.7 Release candidate

```bash
uv run physio-signal-lab freeze-release \
  --config <release-config> \
  --run-id <verified_run_id> \
  --output releases/.tmp-<run_id>

python releases/.tmp-<run_id>/verify_release.py
```

只有 atomic builder 可以将 temporary path rename/publish。

---

# 20. Definition of Done

## 20.1 HRV

完成条件：

- beat topology 显式；
- correction 不全局修改 unaffected intervals；
- RMSSD/pNN50 使用 true adjacency；
- pNN50 unit 明确；
- frequency 不 silent bridge；
- duration/gap/coverage 可见；
- synthetic ground-truth tests 通过；
- legacy outputs quarantine；
- corrected results 与 comparison report 属于同一 run。

## 20.2 Sleep-EDF/YASA

完成条件：

- participant/night IDs 正确；
- primary/secondary/sensitivity windows 预声明；
- baselines 无 target leakage；
- participant-level uncertainty；
- stage/calibration/abstention metrics 完整；
- YASA runtime warning-free、deterministic；
- model/environment hashes 完整；
- reports/predictions/probabilities 同一 run；
- legacy provisional outputs 被正式 supersede。

## 20.3 MIT-BIH PSG

完成条件：

- absolute epoch 正确；
- whole-record QC 取代 start-only readiness；
- respiratory/SpO₂ 统一 proxy naming；
- denominator 与 artifact coverage 明确；
- manual implementation-validation subset 完成；
- regenerated outputs 明确标记 exploratory。

## 20.4 Packaging/release

完成条件：

- no-data package 保留 manifests/schemas；
- core-only CLI 可用；
- config paths 不依赖 CWD；
- strict versioned schemas；
- release atomic 与 byte-stable；
- source/lockfile 包含；
- Linux/Windows verification 通过；
- published reports 指向 verified run IDs。

---

# 21. Review closure matrix 模板

用于 `reports/final_review_response.md`：

| Finding ID | Original risk | Code change | Test evidence | Numerical impact | Residual limitation | Status |
|---|---|---|---|---|---|---|
| HRV-ADJ-001 | False successive RR pairs | ... | ... | ... | ... | Open/Closed |
| HRV-FREQ-001 | Gap interpolation | ... | ... | ... | ... | Open/Closed |
| HRV-ART-001 | Topology-destroying repair | ... | ... | ... | ... | Open/Closed |
| SLEEP-ID-001 | Wrong participant IDs | ... | ... | ... | ... | Open/Closed |
| SLEEP-WIN-001 | WAKE-dominated headline | ... | ... | ... | ... | Open/Closed |
| YASA-ENV-001 | Unsupported model runtime | ... | ... | ... | ... | Open/Closed |
| MIT-EPOCH-001 | Shifted epoch indices | ... | ... | ... | ... | Open/Closed |
| REL-HASH-001 | Cross-platform hash mismatch | ... | ... | ... | ... | Open/Closed |

只有 code、tests、regenerated artifacts 与 report 全部链接后，finding 才可标记 `Closed`。若只修 code、尚未重跑受影响结果，应标记 `Mitigated`。

---

# 22. 最终处置

整改 critical path 为：

```text
provenance freeze
→ RR topology 与 adjacency correction
→ frequency missing-data policy
→ HRV rerun
→ Sleep metadata/evaluation contract
→ warning-free YASA runtime
→ Sleep rerun
→ MIT alignment/QC/proxy correction
→ atomic cross-platform release
```

在该路径完成前：

- 当前 HRV time-domain、frequency-domain 与 artifact-sensitivity results：**invalidated**；
- 当前 Sleep-EDF/YASA results：**provisional**；
- 当前 MIT-BIH respiratory/SpO₂ results：**exploratory proxies**；
- `releases/hrv-core-v0.1.0`：**不是有效的 reproducible release artifact**。

项目适合进行 traceable remediation，而不是推倒重写。现有 configs、intermediate results、tests 与 reports 提供了足够的 audit surface，可以建立清晰的 before/after evidence chain。
