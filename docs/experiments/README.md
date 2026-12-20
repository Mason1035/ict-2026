# 沙盘实验与离线回放

[工程文档](../README.md) · [设备和云端测试](../test_records/README.md) · [软件实验](../../experiments/README.md)

## 先查已有记录

1. [实验批次与水路称重](LAB_SANDBOX_EXPERIMENTS_INDEX_2026-12-10.md)覆盖截至 2026 年 12 月 11 日的实机试验及 12 月 15 日的离线复验。文件名保留初次归档日期。中雨档 1.392 L/min 由水箱称重折算，未测得坡面雨强。
2. [土壤与双 IMU 规则对照](../NODE01_SANDBOX_SOIL_IMU_TEST_ONLY.md)说明 5 次测试中用于回放的 4 场、缺测处理、门槛变化及各档首次触发时间。
3. [12 月 15 日新版逐组数据](NODE01_SANDBOX_REPLAY_2026-12-15.json)按场次、加速度输入和轮询相位保存。可在 `runs` 下查 `cases` 的 `output_transitions`、`peak_relative_tilt` 和 `imu_alarm_ticks`。每版 4 场 × 2 种输入 × 4 个相位，共 32 组、38,402 个判定时点。两版复用同一批输入。
4. [挑战杯实验设计](../../challengecup-2027/09_experiment_design/)提供表格索引。[公开版校验器](../../challengecup-2027/verify_public.py)的 `--git` 模式按台账固定版本核对实验数据。原始采集 CSV 由团队在本地保管。

## 新增实验

B 负责实验设计、`run_id` 和标签规则，A 负责执行与采集。[首轮交接方案](../../algorithm/B_revised/docs/B_EXPERIMENT_PLAN.md)列出计划。建议每场单独建目录，如 `run_001_normal/`、`run_002_rain_light/`、`run_003_rain_medium/`、`run_004_vibration/` 和 `run_005_small_slip/`。

记录实验目的与步骤、环境与土样、硬件与固件版本、标定版本、安装位置与朝向、起止时间、标签区间、证据及备注。记录数据、图片、视频的文件指纹。保留失败场次及异常说明。沙盘结果仅限实验室条件。
