import type { ProvisionalRisk, TelemetryRow } from "./types";

export type SoilPosition = "top" | "middle" | "toe";
export type ImuPosition = "top" | "toe";

type ImuSample = {
  id: ImuPosition;
  valid: boolean;
  ax: number | null;
  ay: number | null;
  az: number | null;
  gx: number | null;
  gy: number | null;
  gz: number | null;
  tilt_deg: number | null;
  vibration_rms: number | null;
};

type TerrainPayload = {
  soil?: Partial<Record<`${SoilPosition}_${"raw" | "pct"}`, number | null>>;
  imu?: ImuSample[];
  experiment?: { run_id?: string | null };
};

export interface ExperimentTerrainReadings {
  soil: Record<SoilPosition, { raw: number | null; relativeIndex: number | null }>;
  imu: Record<ImuPosition, ImuSample | undefined>;
}

export function readExperimentTerrain(
  row: Pick<TelemetryRow, "id" | "payload"> | null | undefined,
  provisional: ProvisionalRisk | null | undefined,
  mockDemo: boolean,
): ExperimentTerrainReadings {
  const payload = row?.payload as TerrainPayload | undefined;
  const index =
    provisional?.soil_calibration?.applicable && provisional.telemetry_id === row?.id
      ? provisional.features.soil_w_rel_pct
      : undefined;
  const usesDemoIndex = mockDemo && payload?.experiment?.run_id === "BACKEND-DEMO";

  function soilAt(position: SoilPosition) {
    return {
      raw: payload?.soil?.[`${position}_raw`] ?? null,
      relativeIndex: (usesDemoIndex ? payload?.soil?.[`${position}_pct`] : index?.[position]) ?? null,
    };
  }

  function imuAt(position: ImuPosition) {
    return payload?.imu?.find((imu) => imu.id === position && imu.valid === true);
  }

  return {
    soil: { top: soilAt("top"), middle: soilAt("middle"), toe: soilAt("toe") },
    imu: { top: imuAt("top"), toe: imuAt("toe") },
  };
}
