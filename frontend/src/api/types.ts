export interface CompanyResult {
  company_id: number
  year_id: number
  year: number
  status: string
}

export interface LedgerImportResult {
  source_document_id: number
  file_hash: string
  import_version: number
  accounts_imported: number
  rows_for_year: number
}

export interface StatementPeriod {
  year: number
  year_id: number | null
  basis: 'persisted_statement'
  unit: 'rial'
  status: string
  value_rial: string | null
  value_million: number | null
  provenance: {
    statement_id: number
    statement_version: number
    line_id: number
    target_note_id: number | null
    note_number: string | null
  } | null
}

export interface StatementLine {
  id: number
  line_order: number
  label: string
  mapped_total: string | null
  target_note_id: number | null
  periods?: { current: StatementPeriod; comparative: StatementPeriod }
}

export interface Statement {
  id: number
  type: string
  label_fa: string
  version: number
  lines: StatementLine[]
  unmatched_comparative_lines?: { label: string; line_order: number; comparative: StatementPeriod }[]
}

export interface StatementsResult {
  statements: Statement[]
  section_labels_fa: Record<string, string>
}

export interface BuildResult {
  statements: { id: number; type: string; version: number }[]
  unmapped_accounts: string[]
}

export interface DrillDownAccount {
  account_full_code: string
  account_name: string
  closing: string
  statement_balance: string | null
  effective_balance: string
  source: {
    filename: string | null
    file_hash: string | null
    sheet: string | null
    row: number
  }
}

export interface DrillDownResult {
  line_id: number
  line_label: string
  mapped_total: string | null
  note: { id: number; note_number: string; title: string } | null
  accounts: DrillDownAccount[]
}

export interface ControlResult {
  code: string
  severity: string
  passed: boolean
  message_fa: string
  /** R2: false means the control could not run; its message says why. */
  ran?: boolean
}

export interface PreflightResult {
  year: number
  can_approve: boolean
  controls: ControlResult[]
}

export interface ApproveResult {
  approved: boolean
  status?: string
  blocking?: { code: string; message_fa: string }[]
}

export interface UnknownAccount {
  account_full_code: string
  account_name: string
  closing: string
  row_count: number
}

export interface UnknownAccountsResult {
  count: number
  accounts: UnknownAccount[]
}

/** R2: explicit control role — C-08 needs retained_earnings, C-10 needs cash. */
export type NoteRole = 'retained_earnings' | 'cash'

export interface NoteSummary {
  note_id: number
  note_number: string
  title: string
  statement: string
  section: string
}

export interface NoteResult {
  note_id: number
  note_number: string
}

export interface MappingResult {
  mapping_id: number
  account_code: string
}

export interface MappingImportResult {
  created: number
  notes_created: number
  errors: string[]
}

export interface AnalysisView {
  key: string
  available: boolean
  reason: string
  identity_ok: boolean | null
  payload: {
    net_operating?: number
    net_investing?: number
    net_financing?: number
    net_change?: number
    opening_cash?: number
    fx_effect?: number
    closing_cash?: number
    section_totals?: Record<string, number>
    lines?: { label: string; note: string; section: string; amount_mr: number }[]
    rows?: { label: string; balances: Record<string, number>; total: number }[]
    provenance?: string
    [key: string]: unknown
  }
}

export interface AnalysisResult {
  year_id: number
  views: AnalysisView[]
}

export interface LedgerPreview { rows_for_year: number; can_import: boolean; errors: { row: number; reason: string }[]; rows: { row: number; account: string; name: string; closing: string }[] }

export interface MappingSourceIssue {
  blocking?: boolean
  sheet: string
  row: number
  column: string
  reason: string
}

export interface MappingSourceSampleRow {
  source_row: number
  account_code: string
  entry_type: string
  t1_code: string
  t4_code: string
  cap_class: string
  note_number: string
  note_title: string
  subnote_title: string
}

export interface MappingSourcePreview {
  preview_id: string
  filename: string
  sheet_name: string
  file_sha256: string
  source_row_count: number
  source_column_count: number
  source_columns: (string | null)[]
  formula_cell_count: number
  duplicate_key_group_count: number
  duplicate_key_groups: { key: string[]; count: number; source_rows: number[] }[]
  issues: MappingSourceIssue[]
  can_confirm: boolean
  sample_rows: MappingSourceSampleRow[]
}

export interface MappingSourceVersionResult {
  mapping_version_id: number
  version: number
  source_document_id: number
  file_sha256: string
  filename: string
  row_count: number
  column_count: number
  replayed: boolean
}

export interface MappingPreview {
  can_import: boolean
  count: number
  errors: { sheet: string; row: number; column: string; reason: string }[]
  rows: { row: number; account_code: string; account_name: string; target_note_number: string; note_title: string; statement: string; section: string; action: string }[]
}

export interface ReferenceCatalogData {
  catalog_id: string
  title: string
  profile: string
  warning: string
  coverage: { root_headings: number; named_children: number; table_components: number; table_axes: number; complete_subnotes: boolean }
  source: { path: string; sha256: string; pages: number }
  groups: Record<string, string>
  navigation_warning: string
  navigation: { key: string; parent: string | null; title: string; source_page: number }[]
  nodes: { key: string; parent: string | null; title: string; group: string; assigned_number: null; source_page: number; source_label: string; kind: string; source_kind: string; aggregation: string; account_target: false; navigation_keys: string[] }[]
}

export interface DraftNote {
  id: string; parent: string | null; position: number; number: string; title: string
  statement: string; section: string; rows: string[]; configuration: string
}
export interface DraftGraph {
  year_id: number; revision: number; notes: DraftNote[]
  dependencies: { source_row: string; target_note: string; target_row: string }[]
  mappings: { id: string; target_note: string }[]
}
export interface DraftState {
  exists: boolean; can_capture?: boolean; revision: number; head: number; digest: string; graph: DraftGraph
  history: { revision: number; digest: string }[]; can_write: boolean
}
export interface DraftChange {
  operation: 'insert' | 'move' | 'delete' | 'update'; note: string; parent: string | null
  position: number; number: string | null; title: string | null
  statement: 'BS' | 'IS' | 'CF' | 'EQ'; section: string; renumber: boolean
}
export interface DraftCommand { revision: number; digest: string; change: DraftChange }
export interface DraftApply extends DraftCommand { request_key: string }
export interface DraftPreview {
  proposed: DraftGraph
  addresses: { note: string; before: string[] | null; after: string[] | null }[]
  affected_formula_rows: string[]; affected_mappings: string[]
  blockers: { kind: 'child' | 'formula' | 'mapping'; identity: string; target: string }[]
}
export interface DraftEvaluation {
  note_id: number | string; note_number: string; title: string
  rows: { row_identity: string; label: string; formula: string; value: string }[]
}

export interface LedgerSourceMappingCounts {
  matched: number
  incomplete: number
  unmatched: number
  ambiguous: number
}

export interface LedgerSourceIssueRow {
  source_row: number
  issues: { column: string; reason: string }[]
}

export interface LedgerSourceExtensionSample {
  source_row: number
  column: string
  value: string | null
  formula: string | null
}

export interface LedgerSourceFormulaSample {
  source_row: number
  column: string
  formula: string | null
  cached_value: string | null
  formula_type: string | null
  shared_index: string | null
  reference: string | null
}

export interface LedgerSourcePreviewSample {
  source_row: number
  account_code: string | null
  account_name: string | null
  general_code: string | null
  detail_codes: (string | null)[]
  detail_names: (string | null)[]
  cap_class: string | null
  amounts: Record<string, string | null>
  mapping: {
    status: 'matched' | 'incomplete' | 'unmatched' | 'ambiguous'
    candidate_ids: number[]
    candidate_source_rows: number[]
    note_number: string | null
    note_title: string | null
    subnote_title: string | null
  }
}

export interface LedgerSourcePreview {
  preview_id: string
  file_sha256: string
  filename: string
  mapping_version_id: number
  mapping_version: number
  parser_version: string
  fingerprint: string
  target_row_count: number
  importable_row_count: number
  skipped_row_count: number
  comparative_row_count: number
  comparative_skipped_row_count: number
  invalid_year_row_count: number
  mapping_counts: LedgerSourceMappingCounts
  extension_cell_count: number
  formula_cell_count: number
  issue_rows: LedgerSourceIssueRow[]
  extension_samples: LedgerSourceExtensionSample[]
  formula_samples: LedgerSourceFormulaSample[]
  sample_rows: LedgerSourcePreviewSample[]
  requires_acknowledgement: boolean
  can_confirm: boolean
}

export interface LedgerSourceVersionResult {
  ledger_source_version_id: number
  version: number
  source_document_id: number
  file_sha256: string
  filename: string
  row_count: number
  comparative_row_count: number
  skipped_row_count: number
  mapping_counts: LedgerSourceMappingCounts
  extension_cell_count: number
  formula_cell_count: number
  receipt_id?: number
  replayed?: boolean
}

export interface LedgerSourceRowsPage {
  version_id: number
  mapping_version_id: number
  source_document_id: number
  filename: string
  file_sha256: string
  total: number
  offset: number
  limit: number
  rows: {
    id: number
    source_row: number
    source_sheet: string
    account_code: string
    account_full_code: string
    account_name: string
    detail_codes: string[]
    opening: string
    debit: string
    credit: string
    closing: string
    mapping_status: string
    mapping_source_entry_id: number | null
    candidates: { id: number; source_row: number; note_number: string; note_title: string; subnote_title: string }[]
  }[]
}


export interface MappingSourceEntryOption {
  id: number
  source_row: number
  account_code: string
  note_number: string
  note_title: string
  subnote_title: string
}

export interface MappingSourceEntriesPage {
  mapping_version_id: number
  total: number
  offset: number
  limit: number
  entries: MappingSourceEntryOption[]
}

export interface LedgerTransferAllocation {
  mapping_entry_id: number
  account_code: string
  note_number: string
  note_title: string
  subnote_title: string
  balance_rial: string
}

export interface LedgerBalanceTransferRecord {
  transfer_id: number
  request_key: string
  amount_rial: string
  origin_mapping_entry_id: number
  origin_delta_rial: string
  destination_mapping_entry_id: number
  destination_delta_rial: string
  reason: string
  evidence: string
  actor_user_id: number
  created_at: string | null
  replayed?: boolean
}

export interface LedgerBalanceTransferResult extends LedgerBalanceTransferRecord {
  replayed: boolean
  raw_closing_rial: string
  remaining_rial: string
  allocations: LedgerTransferAllocation[]
}

export interface LedgerBalanceTransfersPage {
  year_id: number
  ledger_source_version_id: number
  ledger_balance_id: number
  source_row: number
  raw_closing_rial: string
  remaining_rial: string
  allocations: LedgerTransferAllocation[]
  transfers: LedgerBalanceTransferRecord[]
}

export interface CreateLedgerBalanceTransfer {
  destination_mapping_entry_id: number
  amount_rial: string
  request_key: string
  reason: string
  evidence: string
}
