import assert from 'node:assert/strict';
import { code } from './codes.js';

assert.equal(code(' aB '), 'aB', 'C01');
for (const value of ['', '  ']) assert.throws(() => code(value), RangeError, 'C02');
for (const value of [null, 0, undefined]) assert.throws(() => code(value), TypeError, 'C02');
