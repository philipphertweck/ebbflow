import { describe, expect, it } from 'vitest'
import { isAllowedHost } from '../../server/utils/hosts'

const allowed = 'localhost,127.0.0.1'

describe('isAllowedHost', () => {
  it('accepts a host with a port', () => expect(isAllowedHost('localhost:3000', allowed)).toBe(true))
  it('accepts a host without a port', () => expect(isAllowedHost('127.0.0.1', allowed)).toBe(true))
  it('is case-insensitive', () => expect(isAllowedHost('LocalHost:3000', allowed)).toBe(true))
  it('rejects an evil host', () => expect(isAllowedHost('evil.example', allowed)).toBe(false))
  it('rejects a host that merely starts with an allowed one', () =>
    expect(isAllowedHost('localhost.evil.example', allowed)).toBe(false))
  it('rejects a missing header', () => expect(isAllowedHost(undefined, allowed)).toBe(false))
  it('trims spaces in the allowed list', () =>
    expect(isAllowedHost('ebbflow.lan:3000', ' localhost , ebbflow.lan ')).toBe(true))
  it('handles IPv6', () => {
    expect(isAllowedHost('[::1]:3000', 'localhost,[::1]')).toBe(true)
    expect(isAllowedHost('[::1]', 'localhost,[::1]')).toBe(true)
    expect(isAllowedHost('[::1]:3000', allowed)).toBe(false)
  })
})
