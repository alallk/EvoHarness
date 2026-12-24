import assert from 'node:assert/strict';
import * as scores from './score.js';

const functions = Object.entries(scores).filter(([name, value]) =>
  name !== 'default' && typeof value === 'function');
assert.equal(functions.length, 1, 'C01');
const limit = functions[0][1];
for (const [input, expected] of [[-1, 0], [0, 0], [1.25, 1.25], [100, 100], [101, 100]]) {
  assert.equal(limit(input), expected, 'C01');
}
for (const input of ['1', null, undefined]) {
  assert.throws(() => limit(input), TypeError, 'C02');
}
