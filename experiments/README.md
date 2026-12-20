# 软件实验

查找真实实验台的降雨档位、倾角和土壤门槛，请进入[沙盘实验索引](../docs/experiments/README.md)。本目录用于以下两类可复核的软件实验。

| 任务 | 入口 | 适用范围 |
| --- | --- | --- |
| 验证公开数据模型的推理路径 | [Atlas 公开传感器实验](atlas_public_sensor_v1/README.md) · [预训练产物](../ai_training/pretrained/public_sensor_v1/README.md) | 对照 NumPy、ONNX、ATC、OM 和 pyACL，核对工程误差 |
| 验证模拟输入与接口行为 | [静态样例](mock_interface/README.md) · [本地执行器](mock_interface/runner/README.md) · [协议](../docs/protocols/README.md) | 本地执行器覆盖 M01、M02、M07、M08，输入限于模拟用例 |

两类实验均不能提供野外滑坡检出率。[算法交付](../algorithm/README.md)、[物理仿真](../physics_sim/README.md)与[正式训练准备状态](../project_status.json)分别维护。
