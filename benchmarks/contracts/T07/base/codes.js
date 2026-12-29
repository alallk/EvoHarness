export function code(value) {
  if (typeof value !== 'string') throw new TypeError();
  return value.trim();
}
