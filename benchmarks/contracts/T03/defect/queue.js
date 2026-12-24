export class Queue {
  push(value) { this.items ??= []; this.items.push(value); }
  take() { return this.items?.pop(); }
}
