export const showcaseCatalog = [
  { scenario: "A", deviceId: "MOCK-SLOPE-01", code: "STAGE A", label: "稳定基线站", band: "指数 17–21", note: "低含水率 · 坡体稳定基准", tone: "var(--risk-low)" },
  { scenario: "B", deviceId: "MOCK-SLOPE-02", code: "STAGE B", label: "持续暴雨入渗", band: "指数 44–52", note: "强降水冲刷 · 坡脚滞后渗流", tone: "var(--risk-moderate)" },
  { scenario: "C", deviceId: "MOCK-SLOPE-03", code: "STAGE C", label: "位移加速预警", band: "指数 70–77", note: "土体饱和 · 倾角裂缝陡增", tone: "var(--risk-high)" },
  { scenario: "D", deviceId: "MOCK-SLOPE-04", code: "STAGE D", label: "极端滑坡演练", band: "指数 89–94", note: "多模态临界 · 三维滑移响应", tone: "var(--risk-critical)" },
] as const;
