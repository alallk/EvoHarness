import assert from 'node:assert/strict';
import { notify } from './notice.js';

const events = [];
const emit = event => events.push(event);
assert.equal(notify('a', '', emit), true, 'C01');
assert.deepEqual(events, [{ before: 'a', after: '' }], 'C01');
assert.equal(notify('a', 'a', emit), false, 'C02');
assert.equal(events.length, 1, 'C02');
