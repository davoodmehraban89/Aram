import type { DrillDownResult } from '../api/types'
import { formatRial } from '../lib/format'

interface Props {
  result: DrillDownResult
  onClose: () => void
}

export default function DrillDown({ result, onClose }: Props) {
  return (
    <div className="drilldown">
      <div className="row spread">
        <h3>
          ریشه‌یابی: {result.line_label}
          {result.note && <span className="muted"> — یادداشت {result.note.note_number}</span>}
        </h3>
        <button type="button" onClick={onClose}>
          بستن
        </button>
      </div>
      <p className="muted">مبلغ نگاشت‌شده: {formatRial(result.mapped_total)} ریال</p>
      <table>
        <thead>
          <tr>
            <th>کد حساب</th>
            <th>نام حساب</th>
            <th>مبلغ مؤثر (ریال)</th>
            <th>فایل منبع</th>
            <th>برگه</th>
            <th>ردیف</th>
          </tr>
        </thead>
        <tbody>
          {result.accounts.map((acc, i) => (
            <tr key={`${acc.account_full_code}-${acc.source.row}-${i}`}>
              <td className="mono">{acc.account_full_code}</td>
              <td>{acc.account_name}</td>
              <td className="num">{formatRial(acc.effective_balance)}</td>
              <td className="mono">{acc.source.filename ?? '—'}</td>
              <td>{acc.source.sheet ?? '—'}</td>
              <td className="num">{acc.source.row}</td>
            </tr>
          ))}
          {result.accounts.length === 0 && (
            <tr>
              <td colSpan={6} className="muted">
                حساب منبعی برای این خط یافت نشد.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  )
}
