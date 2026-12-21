// Offset of the last page when rows disappeared from under the current one.
export function clampOffset(offset: number, total: number, size: number): number {
  return offset < total ? offset : Math.max(0, Math.floor((total - 1) / size) * size)
}
