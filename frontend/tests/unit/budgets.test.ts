import { describe, expect, it } from 'vitest'
import { amountInput, closestBudgets, goalErrorText, isOver, parseAmount, usedPercent } from '~/utils/budgets'

const budget = (category_id: number, amount: string, spent: string, remaining = '0.00') =>
  ({ category_id, amount, spent, remaining })

describe('parseAmount', () => {
  it('reads German and English input as decimal strings', () => {
    expect(parseAmount('1.234,50 €')).toBe('1234.50')
    expect(parseAmount('1,234.50')).toBe('1234.50')
    expect(parseAmount('250')).toBe('250')
  })
  it('refuses nothing, text, negative and zero', () => {
    for (const input of ['', 'abc', '-5', '0', '0,00', '1,234,5']) expect(parseAmount(input), input).toBeNull()
  })
  it('takes zero for what is already saved, but nothing negative', () => {
    expect(parseAmount('0', true)).toBe('0')
    expect(parseAmount('-0,01', true)).toBeNull()
  })
  it('reads back what an input was filled with', () => {
    for (const locale of ['de', 'en']) expect(parseAmount(amountInput('1234.50', locale))).toBe('1234.50')
  })
})

describe('budgets', () => {
  it('is over only below zero', () => {
    expect(isOver({ remaining: '-0.01' })).toBe(true)
    expect(isOver({ remaining: '0.00' })).toBe(false)
  })
  it('counts refunds as nothing used', () => {
    expect(usedPercent('-10.00', '100.00')).toBe(0)
    expect(usedPercent('150.00', '100.00')).toBe(150)
  })
  it('picks the three closest to the limit, over ones first', () => {
    const items = [
      budget(1, '100', '10'), budget(2, '10', '20'), budget(3, '1000', '900'), budget(4, '50', '25')
    ]
    expect(closestBudgets(items).map(i => i.category_id)).toEqual([2, 3, 4])
    expect(items.map(i => i.category_id)).toEqual([1, 2, 3, 4])
  })
})

describe('goalErrorText', () => {
  it('translates the refusals of the backend', () => {
    const t = (key: string) => key
    expect(goalErrorText(t, 409)).toBe('goals.accountTaken')
    expect(goalErrorText(t, 422)).toBe('goals.invalid')
    expect(goalErrorText(t, 500)).toBe('goals.saveFailed')
  })
})
