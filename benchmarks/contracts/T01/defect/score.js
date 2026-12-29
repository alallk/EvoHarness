export function limitScore(value) {
  return Math.max(0, Math.min(100, value));
}
