export function notify(before, after, emit) {
  if (before === after) return false;
  emit({ before, after });
  return true;
}
