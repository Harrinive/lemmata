import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import {
  canvasPointFromClient,
  computeAxisRange,
  normToCube,
  normalizePointRadii,
  parseFiniteCoord,
  projectPoint3D,
} from '../webview/src/components/compute/scatter3dMath';

describe('scatter3dMath', () => {
  it('rejects empty strings and non-finite coordinates while parsing numeric strings', () => {
    assert.equal(parseFiniteCoord(0), 0);
    assert.equal(parseFiniteCoord(-1.5), -1.5);
    assert.equal(parseFiniteCoord('3.25'), 3.25);
    assert.equal(parseFiniteCoord(' -2 '), -2);
    assert.equal(parseFiniteCoord(''), null);
    assert.equal(parseFiniteCoord('   '), null);
    assert.equal(parseFiniteCoord('nan'), null);
    assert.equal(parseFiniteCoord(Number.NaN), null);
    assert.equal(parseFiniteCoord(Number.POSITIVE_INFINITY), null);
    assert.equal(parseFiniteCoord(null), null);
    assert.equal(parseFiniteCoord(undefined), null);
  });

  it('keeps exact data extrema separate from padded cube bounds', () => {
    const range = computeAxisRange([0, 0.5, 1]);
    assert.equal(range.dataMin, 0);
    assert.equal(range.dataMax, 1);
    assert.ok(range.padMin < 0);
    assert.ok(range.padMax > 1);
    assert.ok(normToCube(0, range, 0.68) > -0.68);
    assert.ok(normToCube(1, range, 0.68) < 0.68);
  });

  it('orients X-Y, X-Z, and Y-Z orthographic presets with positive axes right and up', () => {
    const base = { yaw: 0, pitch: 0, zoom: 1, width: 400, height: 400 };

    const xyOrigin = projectPoint3D(0, 0, 0, { ...base, preset: 'xy' });
    const xyPlusX = projectPoint3D(1, 0, 0, { ...base, preset: 'xy' });
    const xyPlusY = projectPoint3D(0, 1, 0, { ...base, preset: 'xy' });
    assert.ok(xyPlusX.sx > xyOrigin.sx);
    assert.ok(xyPlusY.sy < xyOrigin.sy);

    const xzOrigin = projectPoint3D(0, 0, 0, { ...base, preset: 'xz' });
    const xzPlusX = projectPoint3D(1, 0, 0, { ...base, preset: 'xz' });
    const xzPlusZ = projectPoint3D(0, 0, 1, { ...base, preset: 'xz' });
    assert.ok(xzPlusX.sx > xzOrigin.sx);
    assert.ok(xzPlusZ.sy < xzOrigin.sy);

    const yzOrigin = projectPoint3D(0, 0, 0, { ...base, preset: 'yz' });
    const yzPlusY = projectPoint3D(0, 1, 0, { ...base, preset: 'yz' });
    const yzPlusZ = projectPoint3D(0, 0, 1, { ...base, preset: 'yz' });
    assert.ok(yzPlusY.sx > yzOrigin.sx);
    assert.ok(yzPlusZ.sy < yzOrigin.sy);
  });

  it('preserves pixel-range radii and linearly scales out-of-range magnitudes', () => {
    assert.deepEqual(normalizePointRadii([4.5, 5.2, null]), [4.5, 5.2, 3.8]);
    const scaled = normalizePointRadii([10, 55, 100]);
    assert.ok(Math.abs(scaled[0] - 2.8) < 1e-9);
    assert.ok(Math.abs(scaled[1] - 5.4) < 1e-9);
    assert.ok(Math.abs(scaled[2] - 8.0) < 1e-9);
  });

  it('scales client coordinates to logical canvas width and height', () => {
    const pt = canvasPointFromClient(
      110,
      200,
      { left: 10, top: 20, width: 200, height: 360 },
      400,
      360,
    );
    assert.deepEqual(pt, { cx: 200, cy: 180 });
    assert.equal(
      canvasPointFromClient(0, 0, { left: 0, top: 0, width: 0, height: 100 }, 400, 360),
      null,
    );
  });
});
