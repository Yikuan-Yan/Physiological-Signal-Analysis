# MIT-BIH PSG v2 exploratory proxy 受控重跑与差异审计

## 审计结论

MIT-BIH PSG 的 legacy exploratory outputs 已被受控运行
`20260711T021634Z-3d5e6a8-b78fdcfe-mit-bih-psg-exploratory-proxy-v2` supersede。
新运行修复 absolute epoch alignment，以全记录分窗 QC 取代 start-only readiness，并把所有
未验证 respiratory/SpO₂ 结果迁移为显式、versioned proxy。结果限 implementation validation
与 method-development，不是经过验证的医学评分。

## 运行身份与完整性

| 项目 | 结果 |
| --- | --- |
| Source commit | `3d5e6a87e5f2a06dcf3a412d3610e84092ed9aee` |
| Config SHA-256 | `b78fdcfe064746fb14fb757f724cae36e7b8285582f961a667a5fa0ac60c06ae` |
| Resolved config SHA-256 | `c66267502b8d72263ec46f84492a2751cd41deb0a660a67f69abafcb11f7ac57` |
| Input manifest SHA-256 | `2338c9503fbb44879354f4ad1e17280852f48b2a2cec8eb282d15ece1c6b1144` |
| Records | 18 |
| Manifest artifacts verified | 47 / 47 |
| Identity-bearing CSV / Parquet tables | 12 / 1 |

所有 result artifacts 均通过 byte count 与 SHA-256 校验。CSV、manual-validation Parquet、
report 和 dataset decision 共享一个 `run_id`/config identity。

## Absolute epoch 修正

新 annotation schema 分离：

- `annotation_sequence_index`；
- `absolute_epoch_index`；
- `onset_sample` 与 `onset_seconds`；
- `epoch_duration_seconds`；
- `grid_alignment_error_seconds`。

`slp14`、`slp16`、`slp37`、`slp59`、`slp61` 共 3,284 个 annotation rows 的 sequence 与
absolute coordinate 不同。最大 offset 为 26 epochs，即 `slp16` 的 780 s。新 figure mapping
明确记录 legacy/new filename，例如 sequence 14 对应 absolute epoch 40，而不是把该 event
错误绘制到 recording start 附近。

10 个 records 的首 annotation 比 30 s grid 晚一个 250 Hz sample，即 0.004 s。配置将 tolerance
显式冻结为 0.005 s；最大观测误差为 0.004 s，超过 tolerance 时 fail closed。

## Whole-record channel QC

v2 检查 18 records、101 channels、29,424 个 60 s windows，并输出 valid、missing、flatline、
clipped fractions、longest dropout、dynamic-range quantiles、window count、status 和 reason。

| Record/channel | Longest dropout | Global valid fraction | v2 status |
| --- | ---: | ---: | --- |
| `slp41` / Resp (nasal) | 120 s | 0.99891 | `review_required` |
| `slp60` / SV | 360 s | 0.98831 | `review_required` |

其余 99 channels 为 `pass`。这两段局部长断线在全夜平均 fraction 中很小，但不能再被
start-good 或 global-average-good 静默覆盖；`max_longest_dropout_seconds=60` 是独立 gate。

## Respiratory proxy schema migration

Legacy 的 `ahi_style_events_per_sleep_hour` 与 mild/moderate/severe 风格字段被删除。v2 输出：

- `annotation_event_burden_per_hour_proxy`；
- `proxy_denominator_hours`；
- `proxy_burden_bin`；
- `proxy_limitations`。

18-record token-count 数值与 legacy 完全一致，最大绝对变化为 0。这次变化是语义与 schema
修正，不应被误写为算法性能变化。内部 descriptive bins 为 14 high、2 mid、2 low，且没有
诊断解释；新 artifacts 中没有 legacy severity、screen-positive 或 clinical-priority 字段。

## SpO₂ scaling、mask 与 event-rule 变化

5 个 oxygen records 的 WFDB header unit 均为 `%`，所以 scaling provenance 为
`header_unit_percent_identity` 且 status 为 `confirmed`；其他 13 records 为 `unavailable`。
ambiguous/unsupported unit 会返回 `review_required`，不能进入 quantitative run。

v2 为 `mit_spo2_proxy_v2`，显式冻结 plausible range、dropout/flatline/clipping masks、120 s
pre-event baseline、10 s minimum duration、2% recovery、120 s recovery window、10 s refractory
和 5 s merge gap。invalid samples 不进入 denominator。oxygen records 的全记录 valid coverage
最低为 95.63%。

相对 legacy ODI-like implementation，v2 rate proxy 的变化为：

| Threshold | Records | Median delta | Min delta | Max delta | Max absolute delta |
| --- | ---: | ---: | ---: | ---: | ---: |
| 3% | 5 | +1.818 events/h | -6.485 | +7.318 | 7.318 |
| 4% | 5 | +1.895 events/h | -3.691 | +4.391 | 4.391 |

变化驱动因素是 artifact-aware valid denominator、recovery/refractory/merge rule 与 mask，而不是
生理结论变化。`slp59`、`slp61`、`slp66` 被标记为 artifact review recommended；`slp60`、
`slp67x` 为 implementation-level oxygen review ready。

## Manual implementation-validation subset

已冻结五类 review windows，共 255,002 个 sample rows。Parquet 保存 raw/scaled trace、artifact
masks、candidate-event mask、annotation tokens 和 scaling provenance；index 保存 reviewer decision
与 notes。

| Stratum | Record/absolute epoch | Decision |
| --- | --- | --- |
| Clean oxygen | `slp60` / 4 | `implementation_check_pass` |
| High oxygen artifact | `slp66` / 4 | `artifact_review_required` |
| Non-zero annotation onset | `slp16` / 40 | `implementation_check_pass` |
| Low burden/no event | `slp41` / 0 | `implementation_check_pass` |
| High burden with oxygen mask | `slp59` / 58 | `implementation_check_pass_with_mask` |

该 subset 验证 alignment、scaling、mask 和 bookkeeping implementation，不是 clinical validation。

## 状态与残余限制

- Legacy MIT-BIH results/reports/figures：`superseded`，仅供历史审计。
- 本次 v2 run：`valid`，限 exploratory proxy / implementation evidence。
- Annotation tokens 没有 event-duration、merge、desaturation/arousal adjudication，分母依赖 stage
  annotation；因此不能重建 clinical AHI。
- SpO₂ event rules 尚未与 independent/manual scorer 或外部 cohort 比较，所有字段继续保留
  `_proxy`。
- Generic channel QC 是 implementation-quality gate，不替代 channel-specific physiological review。

## 可重复审计

```powershell
.venv\Scripts\python.exe scripts/audit_mit_v2.py `
  runs/20260711T021634Z-3d5e6a8-b78fdcfe-mit-bih-psg-exploratory-proxy-v2
```

该命令 fail closed 地验证 manifest hashes、run/config identity、epoch offsets、legacy burden
equivalence、whole-record QC、oxygen rate changes 和 manual subset completeness。
