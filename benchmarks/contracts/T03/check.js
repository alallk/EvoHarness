import assert from 'node:assert/strict';
import { Queue } from './queue.js';

const a = new Queue();
const b = new Queue();
assert.equal(a.take(), undefined, 'C01');
a.push('first');
a.push('second');
assert.equal(a.take(), 'first', 'C01');
assert.equal(a.take(), 'second', 'C01');
a.push(0);
a.push(false);
assert.equal(b.take(), undefined, 'C02');
assert.equal(a.take(), 0, 'C02');
assert.equal(a.take(), false, 'C02');
assert.equal(a.take(), undefined, 'C01');
