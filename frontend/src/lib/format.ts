/** Format an exact integer-rial string with Persian-locale thousands separators. */
export function formatRial(value: string | null | undefined): string {
  if (value === null || value === undefined || value === '') return '—'
  const n = Number(value)
  if (!Number.isFinite(n)) return value
  return n.toLocaleString('fa-IR')
}

/** Persian digits for a plain integer (counts, years). */
export function faNumber(value: number): string {
  return value.toLocaleString('fa-IR', { useGrouping: false })
}
