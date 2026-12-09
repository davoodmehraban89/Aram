import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import DraftEditor from './DraftEditor'
import { api } from '../api/client'
import type { DraftState } from '../api/types'
vi.mock('../api/client', () => ({ api: { draftRead: vi.fn(), draftCapture: vi.fn(), draftPreview: vi.fn(), draftApply: vi.fn(), draftEvaluate: vi.fn() } }))
const node = { id: 'uuid-8', parent: null, position: 0, number: '8', title: 'Synthetic eight', statement: 'BS', section: 'Assets', configuration: '{}', rows: ['amount'] }
const state: DraftState = { exists: true, revision: 1, head: 1, digest: 'a'.repeat(64), can_write: true, history: [{ revision: 1, digest: 'a'.repeat(64) }], graph: { year_id: 1, revision: 1, notes: [node], dependencies: [{source_row:'derived', target_note:'uuid-8', target_row:'amount'}], mappings: [] } }
const proposal = { proposed: state.graph, addresses: [{note:node.id, before:['8'], after:['9']}], affected_formula_rows:['derived'], affected_mappings:['map'], blockers:[] }
beforeEach(() => { vi.resetAllMocks(); sessionStorage.clear(); vi.mocked(api.draftRead).mockResolvedValue(state); vi.mocked(api.draftPreview).mockResolvedValue(proposal); vi.mocked(api.draftApply).mockResolvedValue({ revision: 2, digest:'b'.repeat(64) }) })
it('does not capture on browse; captures only explicitly and displays history', async () => {
  vi.mocked(api.draftRead).mockResolvedValueOnce({exists:false} as DraftState)
  render(<DraftEditor yearId={1}/> )
  fireEvent.click(await screen.findByText('ثبت صریح پیش‌نویس از دوره'))
  await screen.findByTestId('draft-revision')
  expect(api.draftCapture).toHaveBeenCalledWith(1)
  expect(api.draftApply).not.toHaveBeenCalled()
})
it('edits metadata, previews exact command, applies and evaluates string money/row identity', async () => {
  render(<DraftEditor yearId={1}/>); await screen.findByTestId('draft-revision')
  fireEvent.change(screen.getByLabelText('عملیات پیش‌نویس'), {target:{value:'move'}})
  fireEvent.change(screen.getByLabelText('یادداشت پیش‌نویس'), {target:{value:node.id}})
  fireEvent.change(screen.getByLabelText('عنوان پیش‌نویس'), {target:{value:'Edited'}})
  fireEvent.change(screen.getByLabelText('شمارهٔ پیش‌نویس'), {target:{value:'9'}})
  fireEvent.change(screen.getByLabelText('صورت مالی پیش‌نویس'), {target:{value:'IS'}})
  fireEvent.change(screen.getByLabelText('بخش پیش‌نویس'), {target:{value:'Other'}})
  fireEvent.change(screen.getByLabelText('والد پیش‌نویس'), {target:{value:''}})
  fireEvent.change(screen.getByLabelText('جایگاه پیش‌نویس'), {target:{value:'0'}})
  fireEvent.click(screen.getByRole('checkbox'))
  fireEvent.click(screen.getByText('پیش‌نمایش تغییرات')); await screen.findByText('پیش‌نمایش شماره‌گذاری و وابستگی‌ها')
  fireEvent.click(screen.getByText('تأیید و ثبت اتمی پیش‌نویس'))
  await waitFor(() => expect(api.draftApply).toHaveBeenCalledWith(1, expect.objectContaining({revision:1, digest:state.digest, request_key:expect.any(String), change:expect.objectContaining({note:node.id, title:'Edited', number:'9', statement:'IS',section:'Other',renumber:true})})))
  await waitFor(() => expect(screen.getByText('بارگذاری آخرین نسخه')).not.toBeDisabled())
  vi.mocked(api.draftEvaluate).mockResolvedValue({ note_id:1, title:'Derived',note_number:'10', rows:[{row_identity:'derived',label:'Synthetic amount',formula:'note("8",0)+5',value:'9007199254740998'}] })
  fireEvent.click(screen.getByText('محاسبهٔ پیش‌نویس Synthetic eight'))
  expect(await screen.findByText('9007199254740998')).toBeInTheDocument()
  expect(screen.getByTestId('draft-dependency')).toHaveTextContent('amount')
})
it('explains all deletion blockers in Persian and never enables apply', async () => {
  vi.mocked(api.draftPreview).mockResolvedValue({...proposal, blockers:[{kind:'child',identity:'child',target:node.id},{kind:'formula',identity:'formula',target:'amount'},{kind:'mapping',identity:'mapping',target:node.id}]})
  render(<DraftEditor yearId={1}/>); await screen.findByTestId('draft-revision')
  fireEvent.change(screen.getByLabelText('عملیات پیش‌نویس'), {target:{value:'delete'}})
  fireEvent.change(screen.getByLabelText('یادداشت پیش‌نویس'), {target:{value:node.id}})
  fireEvent.click(screen.getByText('پیش‌نمایش تغییرات'))
  expect(await screen.findByText(/حذف مسدود است: فرمول وابسته/)).toBeInTheDocument()
  expect(screen.queryByText('تأیید و ثبت اتمی پیش‌نویس')).not.toBeInTheDocument()
})
it('keeps identical key/command on lost response, including close and reopen', async () => {
  vi.mocked(api.draftApply).mockRejectedValueOnce(new Error('network lost'))
  const view = render(<DraftEditor yearId={1}/>); await screen.findByTestId('draft-revision')
  fireEvent.change(screen.getByLabelText('عنوان پیش‌نویس'), {target:{value:'Synthetic new'}})
  fireEvent.click(screen.getByText('پیش‌نمایش تغییرات')); await screen.findByText('پیش‌نمایش شماره‌گذاری و وابستگی‌ها')
  fireEvent.click(screen.getByText('تأیید و ثبت اتمی پیش‌نویس')); await screen.findByText(/network lost/)
  const command = vi.mocked(api.draftApply).mock.calls[0][1]
  view.unmount(); render(<DraftEditor yearId={1}/>); await screen.findByTestId('draft-revision')
  fireEvent.click(screen.getByText('تلاش مجدد همان درخواست ثبت'))
  await waitFor(() => expect(api.draftApply).toHaveBeenLastCalledWith(1,command))
  await waitFor(() => expect(sessionStorage.getItem('aram.draft.undefined.1')).toBeNull())
})
it('clears preview on edits and loads readonly historical revisions', async () => {
  vi.mocked(api.draftRead).mockResolvedValue({...state, history:[{revision:1,digest:state.digest},{revision:2,digest:'b'.repeat(64)}]})
  render(<DraftEditor yearId={1}/>); await screen.findByTestId('draft-revision')
  fireEvent.click(screen.getByText('پیش‌نمایش تغییرات')); await screen.findByText('پیش‌نمایش شماره‌گذاری و وابستگی‌ها')
  fireEvent.change(screen.getByLabelText('عنوان پیش‌نویس'),{target:{value:'Changed'}})
  expect(screen.queryByText('تأیید و ثبت اتمی پیش‌نویس')).not.toBeInTheDocument()
  vi.mocked(api.draftRead).mockResolvedValue({...state,head:2})
  fireEvent.change(screen.getByLabelText('تاریخچهٔ پیش‌نویس'),{target:{value:'2'}})
  await screen.findByText(/این نسخه فقط خواندنی است/)
  fireEvent.click(screen.getByText('بارگذاری آخرین نسخه'))
  await waitFor(() => expect(api.draftRead).toHaveBeenLastCalledWith(1,undefined))
})
it('ignores stale load after unmount and surfaces initial/API failures', async () => {
  let resolve!: (s:DraftState)=>void
  vi.mocked(api.draftRead).mockReturnValueOnce(new Promise(r=>{resolve=r}))
  const view=render(<DraftEditor yearId={1}/>); view.unmount()
  await act(async()=>resolve(state))
  vi.mocked(api.draftRead).mockRejectedValueOnce(new Error('load failed'))
  render(<DraftEditor yearId={2}/>); expect(await screen.findByRole('alert')).toHaveTextContent('load failed')
})
