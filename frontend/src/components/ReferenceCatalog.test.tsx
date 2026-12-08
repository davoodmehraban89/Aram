import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import ReferenceCatalog from './ReferenceCatalog'
import type { ReferenceCatalogData } from '../api/types'

vi.mock('../api/client', () => ({api:{referenceCatalog:vi.fn(),downloadReferenceCatalog:vi.fn()}}))
import { api } from '../api/client'
const data: ReferenceCatalogData = {catalog_id:'reference',title:'Reference example',profile:'Selected example profile',warning:'Not all subnotes',coverage:{root_headings:1,named_children:1,table_components:1,table_axes:0,complete_subnotes:false},source:{path:'reference.pdf',sha256:'public digest',pages:20},groups:{general:'General'},navigation_warning:'Navigation is not an allocation',navigation:[{key:'assets',parent:null,title:'Assets',source_page:1},{key:'current',parent:'assets',title:'Current',source_page:1},{key:'noncurrent',parent:'assets',title:'Noncurrent',source_page:1},{key:'other',parent:null,title:'Other',source_page:1}],nodes:[{key:'topic',parent:null,title:'Root',group:'general',assigned_number:null,source_page:10,source_label:'5',kind:'note',source_kind:'numbered_heading',aggregation:'not_specified',navigation_keys:['current','noncurrent'],account_target:false},{key:'child',parent:'topic',title:'Child',group:'general',assigned_number:null,source_page:11,source_label:'1-5',kind:'disclosure',source_kind:'numbered_heading',aggregation:'alternative_analysis',navigation_keys:[],account_target:false},{key:'grandchild',parent:'child',title:'Grandchild',group:'general',assigned_number:null,source_page:11,source_label:'Column',kind:'table_component',source_kind:'table_column',aggregation:'table_axis_only',navigation_keys:[],account_target:false}]}
beforeEach(()=>{vi.clearAllMocks();vi.mocked(api.referenceCatalog).mockResolvedValue(data)})
it('shows parent and source evidence without assigning year numbers and filters children',async()=>{
  render(<ReferenceCatalog />)
  fireEvent.click(screen.getByText('کتابخانهٔ سرفصل‌های مرجع ـ مستقل از شمارهٔ یادداشت'))
  expect(await screen.findByText('Reference example')).toBeInTheDocument()
  expect(screen.getByText('Root')).toBeInTheDocument()
  fireEvent.change(screen.getByLabelText('جست‌وجوی سرفصل مرجع'),{target:{value:'Child'}})
  expect(screen.getByText('Root')).toBeInTheDocument()
  expect(screen.getByText('Child')).toBeInTheDocument()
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


it('filters a multilevel navigation tree without duplicating overlapping topic IDs', async () => {
  render(<ReferenceCatalog />)
  fireEvent.click(screen.getByText('کتابخانهٔ سرفصل‌های مرجع ـ مستقل از شمارهٔ یادداشت'))
  await screen.findByText('Root')
  const navigation = screen.getByRole('combobox', {name:'مسیر مرور سرفصل‌ها', exact:true})
  fireEvent.change(navigation,{target:{value:'current'}})
  expect(screen.getAllByText('Root')).toHaveLength(1)
  fireEvent.change(navigation,{target:{value:'noncurrent'}})
  expect(screen.getAllByText('Root')).toHaveLength(1)
  fireEvent.change(navigation,{target:{value:'assets'}})
  expect(screen.getAllByText('Root')).toHaveLength(1)
  fireEvent.change(navigation,{target:{value:'other'}})
  expect(screen.queryByText('Root')).not.toBeInTheDocument()
  expect(screen.getByRole('status')).toHaveTextContent('سرفصلی با این مسیر و عبارت پیدا نشد.')
  fireEvent.change(navigation,{target:{value:''}})
  fireEvent.change(screen.getByLabelText('جست‌وجوی سرفصل مرجع'),{target:{value:'Grandchild'}})
  expect(screen.getByText('Root')).toBeInTheDocument()
  expect(screen.getByText('Child')).toBeInTheDocument()
  expect(screen.getByText('Grandchild')).toBeInTheDocument()
  expect(screen.getByText('Navigation is not an allocation')).toBeInTheDocument()
})
