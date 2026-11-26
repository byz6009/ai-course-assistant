import assert from 'node:assert/strict'
import test from 'node:test'
import { samplingPlan } from '../src/utils/sampleVideo.js'

const options = { start: 0, end: '', mode: 'uniform', limit: 12, interval: 5 }

test('uniform samples cover the selected original timeline at segment midpoints', () => {
  assert.deepEqual(samplingPlan(50, { ...options, start: 10, end: 30, limit: 4 }).times, [12.5, 17.5, 22.5, 27.5])
  assert.equal(samplingPlan(120, { ...options, limit: 24 }).times.length, 24)
})
test('fixed intervals stop at the exclusive end or explicit cap', () => {
  const plan = { ...options, mode: 'interval', start: 2, end: 8, interval: 2 }
  assert.deepEqual(samplingPlan(10, plan).times, [2, 4, 6])
  assert.equal(samplingPlan(10, plan).limited, false)
  assert.deepEqual(samplingPlan(10, { ...plan, limit: 2 }).times, [2, 4])
  assert.equal(samplingPlan(10, { ...plan, limit: 2 }).limited, true)
})
test('blank end, fractional seconds and short clips preserve valid unique timestamps', () => {
  assert.deepEqual(samplingPlan(0.003, options).times, [0, 0.001, 0.002])
  assert.deepEqual(samplingPlan(0.4, { ...options, mode: 'interval', start: 0.1, interval: 0.1 }).times, [0.1, 0.2, 0.3])
  assert.equal(samplingPlan(0.0005, options).times[0], 0)
})
test('invalid ranges, intervals and noninteger caps never produce a plan', () => {
  for (const change of [{ start: -1 }, { start: 1, end: 1 }, { end: 9 }, { limit: 0 }, { limit: 25 },
    { limit: 1.2 }, { start: 'bad' }, { mode: 'interval', interval: 0 }, { mode: 'other' }]) {
    assert.throws(() => samplingPlan(8, { ...options, ...change }))
  }
})
