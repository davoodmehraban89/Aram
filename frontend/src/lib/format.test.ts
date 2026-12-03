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

  it('passes through non-numeric strings', () => {
    expect(formatRial('abc')).toBe('abc')
  })
})

describe('faNumber', () => {
  it('renders an integer without grouping', () => {
    expect(faNumber(1404)).toHaveLength(4)
  })
})
