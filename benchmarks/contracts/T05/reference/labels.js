export function labels(values) {
  return [...new Set(values.map(x => x.trim().toLowerCase()).filter(Boolean))];
}
