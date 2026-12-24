import assert from 'node:assert/strict';
import { labels } from './labels.js';

const input = [' B ', 'a', 'b', '  '];
assert.deepEqual(labels([]), [], 'C01');
assert.deepEqual(labels([' X ', ' ']), ['x'], 'C01');
assert.deepEqual(labels(input), ['b', 'a'], 'C02');
assert.deepEqual(input, [' B ', 'a', 'b', '  '], 'C02');
