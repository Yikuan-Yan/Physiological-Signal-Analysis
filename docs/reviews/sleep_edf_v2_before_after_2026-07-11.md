# Sleep-EDF/YASA v2 受控重跑与差异审计

## 审计结论

Sleep-EDF/YASA 的原有 tracked outputs 已被受控运行
`20260711T013859Z-e6efae6-3fd2b2e1-sleep-edf-yasa-v2` 正式 supersede。新运行满足
participant identity、非泄漏 primary window、无 target-aware headline baseline、participant-level
uncertainty、stage/transition/calibration/abstention evidence，以及 warning-free、hash-bound YASA
runtime 要求。该结果仍是 method-development benchmark，不构成临床、诊断或个人睡眠质量结论。

## 运行身份与完整性

| 项目 | 结果 |
| --- | --- |
| Source commit | `e6efae6f93eb907f107a973106e10cfbeef0e9df` |
| Config SHA-256 | `3fd2b2e1d2b700e570b486d88d4f7e547fba917d0e9fb95d3ff83f7a72638027` |
| Input manifest SHA-256 | `49e1483769d2cbe3ccbf08769a8099a4b2900057a2c8dcc9bce54480a90b137a` |
| YASA model SHA-256 | `3d27d440c94c61d8013c81c91693ad88810af2ddae85b62f4bc797f6e2464beb` |
| Worker environment hash | `0002adcf3f8c20cad69b16ccf8ae5b41543e2b68ca16e575d7b614ff4ab60b7b` |
| Participants / records | 20 / 20 |
| Worker warnings | 0 |
| Manifest artifacts verified | 24 / 24 |
| Tables with consistent run/config identity | 15 / 15 |

所有 manifest 中登记的结果文件均通过 byte count 与 SHA-256 复核。预测、概率、metrics、
calibration、window 和 report 共享同一 `run_id` 与 config hash。

## 身份与评价合同修正

- Sleep Cassette filename 被拆分为 cohort、series、两位 subject、night、recording 和 kind；
  `SC4001` 的 participant ID 由错误的 legacy `400` 修正为 `SC4-00`。
- primary evaluation 使用预声明、label-independent 的 `fixed_elapsed_operational` 前 12 小时窗口。
- `full_record` 仅作为 day-night staging sensitivity；reference-label-informed 30 分钟 trim
  仅作为 sensitivity，不进入 primary claim。
- primary baselines 为 always-WAKE、frozen development majority 和 leave-one-participant-out
  majority。per-record majority 只保留在明确命名的 diagnostic oracle 表中。
- uncertainty 以 participant 为第一重采样单位，并在 participant 内按 night 分层抽样；本次
  每名 participant 只有一个 night，因此 second level 暂不增加额外变异。

## Window definition 的数值影响

| Window mode | Label informed | Epochs | Accuracy | Balanced accuracy | Macro-F1 | Kappa |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Fixed elapsed primary | No | 28,782 | 0.8040 | 0.7170 | 0.6573 | 0.6683 |
| Full record sensitivity | No | 54,587 | 0.8236 | 0.7226 | 0.6591 | 0.6761 |
| Reference trim sensitivity | Yes | 20,626 | 0.7477 | 0.6939 | 0.6782 | 0.6546 |

完整记录 accuracy 比 primary 高 0.0195，主要受长 WAKE 区间影响；reference trim accuracy
比 primary 低 0.0563，但 macro-F1 高 0.0209。三组数值不能互换，差异驱动因素是 window
definition，不是模型本身的单一性能变化。

此外，在 `SC4001`、`SC4011` 上对比“完整记录推理后裁剪”和“裁剪输入后重新推理”，平均
14.24% 的 label 改变，mean absolute probability shift 为 0.051832。这证明 input extent
会实质影响 YASA prediction，因此 production-like benchmark 必须冻结 inference window。

## Participant-level uncertainty

| Metric | Point estimate | 95% hierarchical bootstrap CI |
| --- | ---: | ---: |
| Accuracy | 0.8040 | 0.7646–0.8402 |
| Balanced accuracy | 0.7170 | 0.6791–0.7542 |
| Macro-F1 | 0.6573 | 0.6121–0.6992 |
| Cohen's kappa | 0.6683 | 0.6059–0.7240 |

CI 使用固定 seed、1,000 次 participant-then-night resampling。pooled epoch metrics 仅作点估计，
不被错误地当作独立样本 uncertainty。

## Stage、transition 与 selective prediction

Primary stage F1 分别为 WAKE 0.8916、N1 0.3810、N2 0.7508、N3 0.7439、REM 0.5192。
N1 和 REM 仍是主要弱点，overall accuracy 不能替代 stage-specific interpretation。

Stable epochs 的 accuracy/macro-F1 为 0.8283/0.6662；transition-neighborhood epochs 为
0.5694/0.5241。按 confidence 做 selective prediction 时，threshold 0.7 保留 62.9% epochs，
accuracy/macro-F1 提升到 0.9085/0.7739。该结果描述 retained-coverage trade-off，不代表经过
临床校准的 abstention policy。

## YASA runtime compatibility 影响

Legacy runtime 使用 scikit-learn 1.9.0 加载由 0.24.2 序列化的 estimator，并在全部记录产生
`InconsistentVersionWarning`。v2 worker 固定到 model-compatible scikit-learn 0.24.2，20/20
record warning-free，且 two-record repeated smoke test 的 labels/probabilities deterministic。

在相同 28,782 个 primary epochs 上，legacy-warning runtime 与 v2 有 1.595% labels 不同，
mean absolute probability shift 为 0.006406。v2 减 legacy 的 metric 差异为 accuracy
-0.000486、balanced accuracy -0.001152、macro-F1 -0.001367、kappa -0.000708。兼容性修正
对 headline 值影响较小但非零；其影响显著小于 inference extent sensitivity。

## 状态与残余限制

- `legacy_sleep_outputs`：`superseded`，仅供历史审计。
- `sleep_v2_initial_run`：`superseded`，缺少最终 window metrics 与部分 identity fields。
- 本次受控 v2 run：`valid`，限 method-development evidence。
- primary 的固定 12 小时窗口是 operational boundary，不等同于 lights-off/lights-on；当前数据
  未提供可独立验证的外部 sleep-opportunity boundary。
- 当前配置只评价 first available night、20 名参与者及 YASA 3-channel/no-demographics 模型；
  不能外推到完整 Sleep-EDF cohort、其他 channel combinations 或 clinical deployment。
- 尚无 independent sleep-staging baseline 或外部 calibration cohort；这些属于后续 P1/P2 工作。

## 可重复审计

```powershell
.venv\Scripts\python.exe scripts/audit_sleep_v2.py `
  runs/20260711T013859Z-e6efae6-3fd2b2e1-sleep-edf-yasa-v2
```

该命令 fail closed 地复核 manifest bytes/hashes、table identities、窗口指标、participant CI、
legacy runtime compatibility 影响和 inference-extent sensitivity。
