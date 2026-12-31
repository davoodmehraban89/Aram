import { useEffect, useState, type FormEvent } from 'react'
import { api } from '../api/client'
import type {
  LedgerBalanceTransfersPage,
  LedgerSourceRowsPage,
  MappingSourceEntryOption,
} from '../api/types'
import { faNumber, formatRial } from '../lib/format'

type LedgerRow = LedgerSourceRowsPage['rows'][number]

interface Props {
  yearId: number
  versionId: number
  mappingVersionId: number
  row: LedgerRow
}

function newRequestKey(): string {
  return crypto.randomUUID()
}

export default function PartialTransferPanel({
  yearId,
  versionId,
  mappingVersionId,
  row,
}: Props) {
  const [open, setOpen] = useState(false)
  const [history, setHistory] = useState<LedgerBalanceTransfersPage | null>(null)
  const [destinations, setDestinations] = useState<MappingSourceEntryOption[]>([])
  const [search, setSearch] = useState('')
  const [destinationId, setDestinationId] = useState('')
  const [amount, setAmount] = useState('')
  const [reason, setReason] = useState('')
  const [evidence, setEvidence] = useState('')
  const [requestKey, setRequestKey] = useState(newRequestKey)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  useEffect(() => {
    if (!open) return
    let active = true
    setBusy(true)
    setError('')
    Promise.all([
      api.listMappingSourceEntries(yearId, mappingVersionId, '', 0, 100),
      api.getLedgerBalanceTransfers(yearId, versionId, row.id),
    ])
      .then(([page, current]) => {
        if (!active) return
        setDestinations(page.entries.filter((entry) => entry.id !== row.mapping_source_entry_id))
        setHistory(current)
      })
      .catch((cause: unknown) => {
        if (active) setError(cause instanceof Error ? cause.message : String(cause))
      })
      .finally(() => {
        if (active) setBusy(false)
      })
    return () => {
      active = false
    }
  }, [open, yearId, versionId, mappingVersionId, row.id, row.mapping_source_entry_id])

  async function searchDestinations(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const page = await api.listMappingSourceEntries(yearId, mappingVersionId, search, 0, 100)
      setDestinations(page.entries.filter((entry) => entry.id !== row.mapping_source_entry_id))
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setBusy(false)
    }
  }

  async function submitTransfer(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!history || !destinationId || !/^\d+$/.test(amount) || BigInt(amount) <= 0n) return
    if (BigInt(amount) > BigInt(history.remaining_rial)) return
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const result = await api.createLedgerBalanceTransfer(yearId, versionId, row.id, {
        destination_mapping_entry_id: Number(destinationId),
        amount_rial: amount,
        request_key: requestKey,
        reason,
        evidence,
      })
      setHistory((current) =>
        current
          ? {
              ...current,
              raw_closing_rial: result.raw_closing_rial,
              remaining_rial: result.remaining_rial,
              allocations: result.allocations,
              transfers: result.replayed
                ? current.transfers
                : [...current.transfers, result],
            }
          : current,
      )
      setSuccess('انتقال با موفقیت ثبت شد؛ مانده خام دفتر تغییر نکرد.')
      setAmount('')
      setRequestKey(newRequestKey())
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setBusy(false)
    }
  }

  const validAmount = /^\d+$/.test(amount) && amount !== '0'
  const exceedsFree = Boolean(
    history && validAmount && BigInt(amount) > BigInt(history.remaining_rial),
  )

  return (
    <div className="partial-transfer">
      <button type="button" onClick={() => setOpen((value) => !value)}>
        {open ? 'بستن انتقال' : 'انتقال بخشی از مانده'}
      </button>
      {open && (
        <div className="transfer-editor">
          <p>
            مانده خام: <b>{formatRial(row.closing)}</b>
            {history && <> · مانده آزاد: <b>{formatRial(history.remaining_rial)}</b></>}
          </p>
          {history && (
            <div aria-label="تخصیص فعلی مانده">
              {history.allocations.map((item) => (
                <p key={item.mapping_entry_id}>
                  {item.account_code} · یادداشت {item.note_number} · {item.subnote_title || item.note_title}:
                  {' '}<b>{formatRial(item.balance_rial)}</b>
                </p>
              ))}
            </div>
          )}
          <form onSubmit={(event) => void searchDestinations(event)}>
            <label>
              جستجوی مقصد
              <input value={search} onChange={(event) => setSearch(event.target.value)} />
            </label>
            <button type="submit" disabled={busy}>جستجوی مقصدها</button>
          </form>
          <form onSubmit={(event) => void submitTransfer(event)}>
            <label>
              مقصد یادداشت و زیریادداشت
              <select
                aria-label="مقصد انتقال"
                value={destinationId}
                onChange={(event) => {
                  setDestinationId(event.target.value)
                  setRequestKey(newRequestKey())
                }}
                required
              >
                <option value="">انتخاب مقصد</option>
                {destinations.map((entry) => (
                  <option key={entry.id} value={entry.id}>
                    {entry.account_code} · {entry.note_number} · {entry.note_title} · {entry.subnote_title}
                  </option>
                ))}
              </select>
            </label>
            <label>
              مبلغ انتقال (ریال)
              <input
                aria-label="مبلغ انتقال به ریال"
                inputMode="numeric"
                type="text"
                value={amount}
                onChange={(event) => {
                  setAmount(event.target.value)
                  setRequestKey(newRequestKey())
                  setError('')
                  setSuccess('')
                }}
                required
              />
            </label>
            <label>
              دلیل انتقال
              <input
                value={reason}
                onChange={(event) => {
                  setReason(event.target.value)
                  setRequestKey(newRequestKey())
                }}
                required
              />
            </label>
            <label>
              مستند / شماره سند
              <input
                value={evidence}
                onChange={(event) => {
                  setEvidence(event.target.value)
                  setRequestKey(newRequestKey())
                }}
                required
              />
            </label>
            {exceedsFree && <p role="alert">مبلغ از مانده آزاد بیشتر است.</p>}
            <button
              type="submit"
              disabled={
                busy || !history || !destinationId || !validAmount || exceedsFree ||
                !reason.trim() || !evidence.trim()
              }
            >
              {busy ? 'در حال ثبت…' : 'ثبت انتقال دوطرفه'}
            </button>
          </form>
          {history && history.transfers.length > 0 && (
            <div aria-label="تاریخچه انتقال‌ها">
              <h4>تاریخچه انتقال‌ها</h4>
              {history.transfers.map((item) => (
                <p key={item.transfer_id}>
                  {formatRial(item.amount_rial)} ریال · {item.reason} · {item.evidence}
                </p>
              ))}
            </div>
          )}
          {success && <p role="status">{success}</p>}
          {error && !exceedsFree && <p role="alert" className="error">{error}</p>}
          {destinations.length === 0 && !busy && <p>مقصد کاملی در این نسخه نگاشت پیدا نشد.</p>}
        </div>
      )}
      <small>انتقال فقط برای ردیف دارای تطبیق یکتا فعال است.</small>
      <span className="sr-only">{faNumber(row.source_row)}</span>
    </div>
  )
}
