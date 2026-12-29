export function code(value) {
  if (typeof value !== 'string') throw new TypeError();
  if (!value.trim()) throw new RangeError();
  return value.trim();
}
