import { describe, expect, it } from 'vitest'
import { errorDetail, errorStatus } from '~/utils/errors'

const err = (statusCode: number, detail: unknown) => ({ statusCode, data: { detail } })

describe('errorStatus', () => {
  it('reads statusCode', () => {
    expect(errorStatus(err(422, []))).toBe(422)
    expect(errorStatus(err(404, 'x'))).toBe(404)
  })
  it('is 0 without a response', () => expect(errorStatus(new TypeError('fetch failed'))).toBe(0))
  it('is 0 for garbage', () => {
    for (const g of [null, undefined, 'x', 42]) expect(errorStatus(g)).toBe(0)
  })
})

describe('errorDetail', () => {
  it('joins 422 messages', () => {
    const e = err(422, [{ loc: ['a'], msg: 'bad', type: 't' }, { loc: ['b'], msg: 'worse', type: 't' }])
    expect(errorDetail(e, 'fb')).toBe('bad; worse')
  })
  it('uses a string detail (409)', () => {
    expect(errorDetail(err(409, 'A sync is already running'), 'fb')).toBe('A sync is already running')
  })
  it('uses the fallback for 404 without detail, network errors and garbage', () => {
    expect(errorDetail({ statusCode: 404 }, 'fb')).toBe('fb')
    expect(errorDetail(new TypeError('fetch failed'), 'fb')).toBe('fb')
    for (const g of [null, undefined, 'x', 42, err(422, [])]) expect(errorDetail(g, 'fb')).toBe('fb')
  })
})
