export function limitScore(value) {
  if (typeof value !== 'number') throw new TypeError();
  return Math.max(0, Math.min(100, value));
}
