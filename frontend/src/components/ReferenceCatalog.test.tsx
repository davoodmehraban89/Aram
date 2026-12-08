import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import ReferenceCatalog from './ReferenceCatalog'

vi.mock('../api/client', () => ({api:{referenceCatalog:vi.fn(),downloadReferenceCatalog:vi.fn()}}))
import { api } from '../api/client'
const data={catalog_id:'reference',title:'Reference example',profile:'Selected example profile',warning:'Not all subnotes',coverage:{root_headings:1,named_children:1,complete_subnotes:false},source:{path:'reference.pdf',sha256:'public digest',pages:20},groups:{general:'General'},nodes:[{key:'topic',parent:null,title:'Root',group:'general',assigned_number:null,source_page:10,source_label:'5'},{key:'child',parent:'topic',title:'Child',group:'general',assigned_number:null,source_page:11,source_label:'1-5'}]}
beforeEach(()=>{vi.clearAllMocks();vi.mocked(api.referenceCatalog).mockResolvedValue(data)})
it('shows parent and source evidence without assigning year numbers and filters children',async()=>{
  render(<ReferenceCatalog />)
  fireEvent.click(screen.getByText('کتابخانهٔ سرفصل‌های مرجع ـ مستقل از شمارهٔ یادداشت'))
  expect(await screen.findByText('Reference example')).toBeInTheDocument()
  expect(screen.getByText('Root')).toBeInTheDocument()
  fireEvent.change(screen.getByLabelText('جست‌وجوی سرفصل مرجع'),{target:{value:'Child'}})
  expect(screen.getByText('Root')).toBeInTheDocument()
  expect(screen.getByText(/Child —/)).toBeInTheDocument()
  fireEvent.change(screen.getByLabelText('جست‌وجوی سرفصل مرجع'),{target:{value:'absent'}})
  expect(screen.queryByText('Root')).not.toBeInTheDocument()
})
it('downloads and displays export failures with retry',async()=>{
  vi.mocked(api.downloadReferenceCatalog).mockRejectedValueOnce(new Error('download failed')).mockResolvedValueOnce(undefined)
  render(<ReferenceCatalog />)
  fireEvent.click(screen.getByText('کتابخانهٔ سرفصل‌های مرجع ـ مستقل از شمارهٔ یادداشت'))
  const button=await screen.findByText('دریافت فهرست مرجع Excel ـ فقط برای مرور')
  fireEvent.click(button)
  expect(await screen.findByRole('alert')).toHaveTextContent('download failed')
  fireEvent.click(button)
  await waitFor(()=>expect(screen.queryByRole('alert')).not.toBeInTheDocument())
})
it('handles load error then explicit retry',async()=>{
  vi.mocked(api.referenceCatalog).mockRejectedValueOnce(new Error('load failed'))
  render(<ReferenceCatalog />)
  fireEvent.click(screen.getByText('کتابخانهٔ سرفصل‌های مرجع ـ مستقل از شمارهٔ یادداشت'))
  expect(await screen.findByRole('alert')).toHaveTextContent('load failed')
  fireEvent.click(screen.getByText('دریافت دوبارهٔ فهرست'))
  expect(await screen.findByText('Reference example')).toBeInTheDocument()
})
