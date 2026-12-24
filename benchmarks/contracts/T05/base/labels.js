export function labels(values) {
  return values.map(x => x.trim().toLowerCase()).filter(Boolean);
}
