export type ProjectionPreset = '3d' | 'xy' | 'xz' | 'yz';

export interface AxisRange {
  dataMin: number;
  dataMax: number;
  padMin: number;
  padMax: number;
}

export interface Project3DOptions {
  preset: ProjectionPreset;
  yaw: number;
  pitch: number;
  zoom: number;
  width: number;
  height: number;
}

export function parseFiniteCoord(val: number | string | null | undefined): number | null {
  if (typeof val === 'number') {
    return Number.isFinite(val) ? val : null;
  }
  if (typeof val === 'string') {
    const trimmed = val.trim();
    if (!trimmed) return null;
    const parsed = Number(trimmed);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
}

export function computeAxisRange(vals: number[]): AxisRange {
  if (vals.length === 0) {
    return { dataMin: 0, dataMax: 1, padMin: 0, padMax: 1 };
  }
  let lo = Infinity;
  let hi = -Infinity;
  for (const v of vals) {
    if (v < lo) lo = v;
    if (v > hi) hi = v;
  }
  if (!Number.isFinite(lo) || !Number.isFinite(hi)) {
    return { dataMin: 0, dataMax: 1, padMin: 0, padMax: 1 };
  }
  if (Math.abs(hi - lo) < 1e-12) {
    const pad = Math.abs(lo) > 1e-6 ? Math.abs(lo) * 0.1 : 1.0;
    return { dataMin: lo, dataMax: hi, padMin: lo - pad, padMax: hi + pad };
  }
  const pad = (hi - lo) * 0.04;
  return { dataMin: lo, dataMax: hi, padMin: lo - pad, padMax: hi + pad };
}

export function normToCube(val: number, range: AxisRange, halfSpan: number): number {
  const span = range.padMax - range.padMin;
  if (span <= 1e-15) return 0;
  return (((val - range.padMin) / span) * 2 - 1) * halfSpan;
}

export function normalizePointRadii(
  sizes: Array<number | null>,
  defaultRadius = 3.8,
): number[] {
  let lo = Infinity;
  let hi = -Infinity;
  let hasFinite = false;
  for (const s of sizes) {
    if (typeof s === 'number' && Number.isFinite(s)) {
      hasFinite = true;
      if (s < lo) lo = s;
      if (s > hi) hi = s;
    }
  }
  if (!hasFinite) {
    return sizes.map(() => defaultRadius);
  }
  const alreadyPixelSized = lo >= 2.0 && hi <= 9.0;
  if (alreadyPixelSized) {
    return sizes.map((s) =>
      typeof s === 'number' && Number.isFinite(s)
        ? Math.max(2.6, Math.min(8.5, s))
        : defaultRadius,
    );
  }
  const span = hi - lo;
  return sizes.map((s) => {
    if (typeof s !== 'number' || !Number.isFinite(s)) return defaultRadius;
    if (span <= 1e-12) return 4.8;
    const t = (s - lo) / span;
    return 2.8 + t * (8.0 - 2.8);
  });
}

export function presetAngles(preset: ProjectionPreset): { yaw: number; pitch: number } {
  switch (preset) {
    case 'xy':
      return { yaw: 0, pitch: 0 };
    case 'xz':
      return { yaw: 0, pitch: -Math.PI / 2 };
    case 'yz':
      return { yaw: -Math.PI / 2, pitch: 0 };
    case '3d':
      return { yaw: -0.68, pitch: 0.42 };
  }
}

export function projectPoint3D(
  x: number,
  y: number,
  z: number,
  opts: Project3DOptions,
): { sx: number; sy: number; depth: number } {
  const { preset, yaw, pitch, zoom, width, height } = opts;
  const fov = Math.min(width, height) * 0.92 * zoom;
  if (preset === 'xy') {
    const s = fov * 0.36;
    return { sx: width * 0.5 + x * s, sy: height * 0.5 - y * s, depth: z };
  }
  if (preset === 'xz') {
    const s = fov * 0.36;
    return { sx: width * 0.5 + x * s, sy: height * 0.5 - z * s, depth: -y };
  }
  if (preset === 'yz') {
    const s = fov * 0.36;
    return { sx: width * 0.5 + y * s, sy: height * 0.5 - z * s, depth: x };
  }
  const cy = Math.cos(yaw);
  const sy = Math.sin(yaw);
  const cp = Math.cos(pitch);
  const sp = Math.sin(pitch);
  const x1 = x * cy - z * sy;
  const z1 = x * sy + z * cy;
  const y2 = y * cp - z1 * sp;
  const z2 = y * sp + z1 * cp;
  const dist = 3.25;
  const s = fov / (dist - z2);
  return { sx: width * 0.5 + x1 * s, sy: height * 0.52 - y2 * s, depth: z2 };
}

export function canvasPointFromClient(
  clientX: number,
  clientY: number,
  rect: { left: number; top: number; width: number; height: number },
  logicalW: number,
  logicalH: number,
): { cx: number; cy: number } | null {
  if (rect.width <= 0 || rect.height <= 0) return null;
  return {
    cx: ((clientX - rect.left) / rect.width) * logicalW,
    cy: ((clientY - rect.top) / rect.height) * logicalH,
  };
}
