/** Format an exact integer-rial string with Persian-locale thousands separators. */
export function formatRial(value: string | null | undefined): string {
  if (value === null || value === undefined || value === '') return '—'
  // The API supplies decimal integer strings. Number would silently round
  // amounts beyond 2^53; BigInt keeps every rial, including negative balances.
  // Do not interpret fractional, exponent, radix or whitespace input as money.
  if (!/^[+-]?[0-9]+$/.test(value)) return value
  return BigInt(value).toLocaleString('fa-IR')
}

/** Persian digits for a plain integer (counts, years). */
export function faNumber(value: number): string {
  return value.toLocaleString('fa-IR', { useGrouping: false })
}
