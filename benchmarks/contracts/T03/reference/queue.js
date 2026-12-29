export class Queue {
  #items = [];
  push(value) { this.#items.push(value); }
  take() { return this.#items.shift(); }
}
