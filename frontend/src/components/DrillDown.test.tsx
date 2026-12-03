import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { DrillDownResult } from '../api/types'
import DrillDown from './DrillDown'

const result: DrillDownResult = {
  line_id: 1,
  line_label: '۱۰ — دارایی‌های جاری',
  mapped_total: '673740637',
  note: { id: 5, note_number: '10', title: 'دارایی‌های جاری' },
  accounts: [
    {
      account_full_code: '1101',
      account_name: 'نقد و بانک',
      closing: '0',
      statement_balance: '673740637',
      effective_balance: '673740637',
      source: { filename: 'source_1404.xlsx', file_hash: 'abc', sheet: 'Sheet1', row: 42 },
    },
  ],
}

describe('DrillDown', () => {
  it('renders the source file and row for traceability', () => {
    render(<DrillDown result={result} onClose={vi.fn()} />)
    expect(screen.getByText('source_1404.xlsx')).toBeInTheDocument()
    expect(screen.getByText('42')).toBeInTheDocument()
    expect(screen.getByText('نقد و بانک')).toBeInTheDocument()
  })
})
