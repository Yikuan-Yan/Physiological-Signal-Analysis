Run ID: `20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2`

Config SHA-256: `29093352a5516950c024050a983ae7eb873bc9fd1b1bdd8f74d908af84c52325`

# MIT-BIH PSG Exploratory Respiratory/Oxygen Proxy Report

## Scope

This is an implementation and method-development report. Annotation-token and oxygen outputs are exploratory proxies, not validated medical scores.

Records: slp01a, slp01b, slp02a, slp02b, slp03, slp04, slp14, slp16, slp32, slp37, slp41, slp45, slp48, slp59, slp60, slp61, slp66, slp67x.

## Annotation Burden Proxy

| record | sleep proxy h | tokens | tokens/h proxy | descriptive bin | source AHI | proxy-source delta |
| --- | --- | --- | --- | --- | --- | --- |
| slp01a | 1.93 | 37 | 19.1 | mid_proxy_burden | 17.0 | 2.1 |
| slp01b | 1.50 | 60 | 40.0 | high_proxy_burden | 22.3 | 17.7 |
| slp02a | 2.57 | 80 | 31.2 | high_proxy_burden | 34.0 | -2.8 |
| slp02b | 1.35 | 28 | 20.7 | mid_proxy_burden | 22.2 | -1.5 |
| slp03 | 4.74 | 250 | 52.7 | high_proxy_burden | 43.0 | 9.7 |
| slp04 | 4.65 | 339 | 72.9 | high_proxy_burden | 59.8 | 13.1 |
| slp14 | 3.27 | 170 | 52.0 | high_proxy_burden | 30.7 | 21.3 |
| slp16 | 3.15 | 252 | 80.0 | high_proxy_burden | 53.1 | 26.9 |
| slp32 | 2.05 | 110 | 53.7 | high_proxy_burden | 22.1 | 31.6 |
| slp37 | 5.19 | 567 | 109.2 | high_proxy_burden | 100.8 | 8.4 |
| slp41 | 4.59 | 0 | 0.0 | low_proxy_burden | 60.0 | -60.0 |
| slp45 | 5.31 | 0 | 0.0 | low_proxy_burden | 5.0 | -5.0 |
| slp48 | 4.55 | 277 | 60.9 | high_proxy_burden | 46.8 | 14.1 |
| slp59 | 2.65 | 184 | 69.4 | high_proxy_burden | 55.3 | 14.1 |
| slp60 | 3.53 | 291 | 82.4 | high_proxy_burden | 59.2 | 23.2 |
| slp61 | 4.97 | 244 | 49.1 | high_proxy_burden | 41.2 | 7.9 |
| slp66 | 2.20 | 219 | 99.5 | high_proxy_burden | 65.5 | 34.0 |
| slp67x | 0.68 | 54 | 79.0 | high_proxy_burden | 0.7 | 78.3 |

The low/mid/high bins are internal descriptive bins with no diagnostic interpretation. The denominator is included sleep-stage annotation time.

## Source Comparison Audit

| record | proxy | source AHI | delta | status | priority |
| --- | --- | --- | --- | --- | --- |
| slp67x | 79.0 | 0.7 | 78.3 | needs_manual_review | manual_review_high |
| slp66 | 99.5 | 65.5 | 34.0 | needs_manual_review | manual_review_high |
| slp32 | 53.7 | 22.1 | 31.6 | needs_manual_review | manual_review_high |
| slp16 | 80.0 | 53.1 | 26.9 | needs_manual_review | manual_review_high |
| slp60 | 82.4 | 59.2 | 23.2 | needs_manual_review | manual_review_high |
| slp14 | 52.0 | 30.7 | 21.3 | needs_manual_review | manual_review_high |
| slp01b | 40.0 | 22.3 | 17.7 | needs_manual_review | manual_review_high |
| slp59 | 69.4 | 55.3 | 14.1 | needs_manual_review | manual_review_high |
| slp48 | 60.9 | 46.8 | 14.1 | needs_manual_review | manual_review_high |
| slp04 | 72.9 | 59.8 | 13.1 | needs_manual_review | manual_review_high |
| slp41 | 0.0 | 60.0 | -60.0 | source_ahi_estimated_annotation_unavailable | separate_source_review |
| slp45 | 0.0 | 5.0 | -5.0 | source_ahi_estimated_annotation_unavailable | separate_source_review |
| slp03 | 52.7 | 43.0 | 9.7 | roughly_aligned | manual_review_medium |
| slp37 | 109.2 | 100.8 | 8.4 | roughly_aligned | manual_review_medium |
| slp61 | 49.1 | 41.2 | 7.9 | roughly_aligned | manual_review_medium |
| slp02a | 31.2 | 34.0 | -2.8 | roughly_aligned | low |
| slp01a | 19.1 | 17.0 | 2.1 | roughly_aligned | low |
| slp02b | 20.7 | 22.2 | -1.5 | roughly_aligned | low |

## Whole-record Channel QC

| record | channel | windows | valid fraction | missing fraction | flatline fraction | clipped fraction | longest dropout s | QC |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| slp01a | ECG | 120 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp01a | BP | 120 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp01a | EEG (C4-A1) | 120 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp01a | Resp (sum) | 120 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp01b | ECG | 180 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp01b | BP | 180 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp01b | EEG (C4-A1) | 180 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp01b | Resp (sum) | 180 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp02a | ECG | 180 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp02a | BP | 180 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp02a | EEG (O2-A1) | 180 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp02a | Resp (nasal) | 180 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp02b | ECG | 135 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp02b | BP | 135 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp02b | EEG (O2-A1) | 135 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp02b | Resp (nasal) | 135 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp03 | ECG | 360 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp03 | BP | 360 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp03 | EEG (C3-O1) | 360 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp03 | Resp (nasal) | 360 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp04 | ECG | 360 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp04 | BP | 360 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp04 | EEG (C3-O1) | 360 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp04 | Resp (nasal) | 360 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp14 | ECG | 360 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp14 | BP | 360 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp14 | EEG (C3-O1) | 360 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp14 | Resp (nasal) | 360 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp16 | ECG | 360 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp16 | BP | 360 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp16 | EEG (C3-O1) | 360 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp16 | Resp (nasal) | 360 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp32 | ECG | 320 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp32 | BP | 320 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp32 | EEG (C4-A1) | 320 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp32 | Resp (nasal) | 320 | 0.999 | 0.000 | 0.001 | 0.001 | 60.0 | pass |
| slp32 | Resp (chest) | 320 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp32 | EOG | 320 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp32 | EMG | 320 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp37 | ECG | 350 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp37 | BP | 350 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp37 | EEG (C4-A1) | 350 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp37 | Resp (nasal) | 350 | 1.000 | 0.000 | 0.000 | 0.000 | 60.0 | pass |
| slp37 | Resp (abdominal) | 350 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp37 | EOG (right) | 350 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp37 | EMG | 350 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp41 | ECG | 390 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp41 | BP | 390 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp41 | EEG (C4-A1) | 390 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp41 | Resp (nasal) | 390 | 0.999 | 0.000 | 0.000 | 0.001 | 120.0 | review_required |
| slp41 | Resp (abdominal) | 390 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp41 | EOG (right) | 390 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp41 | EMG | 390 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp45 | ECG | 380 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp45 | BP | 380 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp45 | EEG (C3-O1) | 380 | 1.000 | 0.000 | 0.000 | 0.000 | 60.0 | pass |
| slp45 | Resp (nasal) | 380 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp45 | Resp (abdominal) | 380 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp45 | EOG (right) | 380 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp45 | EMG | 380 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp48 | ECG | 380 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp48 | BP | 380 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp48 | EEG (C3-O1) | 380 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp48 | Resp (nasal) | 380 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp48 | Resp (chest) | 380 | 1.000 | 0.000 | 0.000 | 0.000 | 60.0 | pass |
| slp48 | EOG (right) | 380 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp48 | EMG | 380 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp59 | ECG | 240 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp59 | BP | 240 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp59 | EEG (C3-O1) | 240 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp59 | Resp (nasal) | 240 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp59 | Resp (abdominal) | 240 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp59 | SV | 240 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp59 | SO2 | 240 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp60 | ECG | 355 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp60 | BP | 355 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp60 | EEG (C3-O1) | 355 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp60 | Resp (abdominal) | 355 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp60 | Resp (nasal) | 355 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp60 | SV | 355 | 0.988 | 0.000 | 0.011 | 0.003 | 360.0 | review_required |
| slp60 | SO2 | 355 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp61 | ECG | 370 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp61 | BP | 370 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp61 | EEG (C3-O1) | 370 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp61 | Resp (abdominal) | 370 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp61 | SV | 370 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp61 | SO2 | 370 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp66 | ECG | 220 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp66 | BP | 220 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp66 | EEG (C3-O1) | 220 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp66 | Resp (nasal) | 220 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp66 | Resp (abdomen) | 220 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp66 | SV | 220 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp66 | SO2 | 220 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp67x | ECG | 77 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp67x | BP | 77 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp67x | EEG (C3-O1) | 77 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp67x | Resp (nasal) | 77 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp67x | Resp (chest) | 77 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp67x | SV | 77 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |
| slp67x | SO2 | 77 | 1.000 | 0.000 | 0.000 | 0.000 | 0.0 | pass |

## Oxygen Proxy

| record | status | unit | scaling | valid sleep h | 3% rate proxy | 4% rate proxy | rule |
| --- | --- | --- | --- | --- | --- | --- | --- |
| slp01a | no_spo2_channel |  | no_spo2_channel | NA | NA | NA | mit_spo2_proxy_v2 |
| slp01b | no_spo2_channel |  | no_spo2_channel | NA | NA | NA | mit_spo2_proxy_v2 |
| slp02a | no_spo2_channel |  | no_spo2_channel | NA | NA | NA | mit_spo2_proxy_v2 |
| slp02b | no_spo2_channel |  | no_spo2_channel | NA | NA | NA | mit_spo2_proxy_v2 |
| slp03 | no_spo2_channel |  | no_spo2_channel | NA | NA | NA | mit_spo2_proxy_v2 |
| slp04 | no_spo2_channel |  | no_spo2_channel | NA | NA | NA | mit_spo2_proxy_v2 |
| slp14 | no_spo2_channel |  | no_spo2_channel | NA | NA | NA | mit_spo2_proxy_v2 |
| slp16 | no_spo2_channel |  | no_spo2_channel | NA | NA | NA | mit_spo2_proxy_v2 |
| slp32 | no_spo2_channel |  | no_spo2_channel | NA | NA | NA | mit_spo2_proxy_v2 |
| slp37 | no_spo2_channel |  | no_spo2_channel | NA | NA | NA | mit_spo2_proxy_v2 |
| slp41 | no_spo2_channel |  | no_spo2_channel | NA | NA | NA | mit_spo2_proxy_v2 |
| slp45 | no_spo2_channel |  | no_spo2_channel | NA | NA | NA | mit_spo2_proxy_v2 |
| slp48 | no_spo2_channel |  | no_spo2_channel | NA | NA | NA | mit_spo2_proxy_v2 |
| slp59 | available | % | header_unit_percent_identity | 2.644 | 40.1 | 36.3 | mit_spo2_proxy_v2 |
| slp60 | available | % | header_unit_percent_identity | 3.464 | 48.2 | 39.0 | mit_spo2_proxy_v2 |
| slp61 | available | % | header_unit_percent_identity | 4.939 | 28.3 | 28.5 | mit_spo2_proxy_v2 |
| slp66 | available | % | header_unit_percent_identity | 2.200 | 55.0 | 26.4 | mit_spo2_proxy_v2 |
| slp67x | available | % | header_unit_percent_identity | 0.683 | 39.5 | 20.5 | mit_spo2_proxy_v2 |

The versioned rule records baseline, duration, recovery, refractory and merge parameters. Invalid samples are excluded from the denominator.

## Review Evidence

Oxygen review rows: 18; event-window rows: 140; exploratory indicator rows: 72.

Generated event plots:

- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp01a_absolute_epoch_0012.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp01a_absolute_epoch_0013.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp01b_absolute_epoch_0145.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp01b_absolute_epoch_0147.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp02a_absolute_epoch_0008.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp02a_absolute_epoch_0009.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp02b_absolute_epoch_0055.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp02b_absolute_epoch_0067.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp03_absolute_epoch_0000.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp03_absolute_epoch_0001.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp04_absolute_epoch_0001.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp04_absolute_epoch_0002.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp14_absolute_epoch_0022.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp14_absolute_epoch_0023.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp16_absolute_epoch_0040.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp16_absolute_epoch_0043.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp32_absolute_epoch_0094.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp32_absolute_epoch_0095.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp37_absolute_epoch_0003.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp37_absolute_epoch_0004.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp48_absolute_epoch_0012.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp48_absolute_epoch_0014.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp59_absolute_epoch_0058.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp59_absolute_epoch_0060.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp60_absolute_epoch_0004.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp60_absolute_epoch_0007.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp61_absolute_epoch_0039.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp61_absolute_epoch_0040.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp66_absolute_epoch_0004.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp66_absolute_epoch_0005.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp67x_absolute_epoch_0000.png`
- `runs/.20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2.pending/figures/slp67x_absolute_epoch_0004.png`
