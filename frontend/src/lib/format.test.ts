import { describe, expect, it } from 'vitest'
import { faNumber, formatRial } from './format'

describe('formatRial', () => {
  it('returns a dash for empty values', () => {
    expect(formatRial(null)).toBe('—')
    expect(formatRial(undefined)).toBe('—')
    expect(formatRial('')).toBe('—')
  })

  it('groups thousands with Persian digits', () => {
    const out = formatRial('1234567')
    // fa-IR renders Persian digits (۱۲۳۵۶۷) with the ٬ separator.
    expect(out).toContain('۱')
    expect(out).toContain('۲۳')
    expect(out).toContain('۵۶')
    expect(out).not.toContain('1234567')
  })

  it.each([
    ['9007199254740993', '۹٬۰۰۷٬۱۹۹٬۲۵۴٬۷۴۰٬۹۹۳'],
    ['-9007199254740993', '\u200e−۹٬۰۰۷٬۱۹۹٬۲۵۴٬۷۴۰٬۹۹۳'],
    ['123456789012345678901234567890', '۱۲۳٬۴۵۶٬۷۸۹٬۰۱۲٬۳۴۵٬۶۷۸٬۹۰۱٬۲۳۴٬۵۶۷٬۸۹۰'],
    ['0', '۰'],
    ['-0', '۰'],
    ['+0001234', '۱٬۲۳۴'],
    ['1234567', '۱٬۲۳۴٬۵۶۷'],
    ['-1234', '\u200e−۱٬۲۳۴'],
  ])('formats %s without losing an integer digit', (input, expected) => {
    expect(formatRial(input)).toBe(expected)
  })

  it.each(['abc', 'NaN', 'Infinity', '1.5', '1e6', '0x10', ' ', '۱۲۳'])(
    'passes unsupported integer syntax through: %s',
    (value) => expect(formatRial(value)).toBe(value),
  )
})

describe('faNumber', () => {
  it('renders an integer without grouping', () => {
    expect(faNumber(1404)).toHaveLength(4)
  })
})
