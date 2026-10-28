/** Isometric coordinate math, copied from NeuroClient and kept deliberately small. */
import { TILEMAP_GRID_SIZE } from "./tilemapConfig";

export const TILE_W = TILEMAP_GRID_SIZE.tileW;
export const TILE_H = TILEMAP_GRID_SIZE.tileH;

export interface TileSize {
  tileW: number;
  tileH: number;
}

/** Grid coords to world-space screen position (tile center). */
export function toIso(gx: number, gy: number, size: TileSize = { tileW: TILE_W, tileH: TILE_H }): { sx: number; sy: number } {
  return {
    sx: (gx - gy) * (size.tileW / 2),
    sy: (gx + gy) * (size.tileH / 2)
  };
}

/** Iso diamond corner offsets from tile center. */
export function diamond(size: TileSize = { tileW: TILE_W, tileH: TILE_H }) {
  return {
    n: { x: 0, y: -(size.tileH / 2) },
    e: { x: size.tileW / 2, y: 0 },
    s: { x: 0, y: size.tileH / 2 },
    w: { x: -(size.tileW / 2), y: 0 }
  } as const;
}

export const DIAMOND = diamond();

/** World-space screen position to fractional grid coords. */
export function fromIso(sx: number, sy: number, size: TileSize = { tileW: TILE_W, tileH: TILE_H }): { gx: number; gy: number } {
  return {
    gx: (sx / (size.tileW / 2) + sy / (size.tileH / 2)) / 2,
    gy: (sy / (size.tileH / 2) - sx / (size.tileW / 2)) / 2
  };
}

/** World-space screen position to snapped integer tile coords. */
export function screenToTile(sx: number, sy: number, size: TileSize = { tileW: TILE_W, tileH: TILE_H }): [number, number] {
  const { gx, gy } = fromIso(sx, sy, size);
  return [Math.floor(gx + 0.5), Math.floor(gy + 0.5)];
}
