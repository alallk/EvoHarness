export function notify(before, after, emit) {
  emit({ before, after });
  return before !== after;
}
