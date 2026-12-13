// Types and calls for the review API (`dharatal serve`).

export type Severity = "critical" | "major" | "minor" | "advisory"
export type Category = "arithmetic" | "cross_document" | "code" | "completeness" | "ground"
export type Decision = "pending_review" | "accepted" | "rejected" | "referred"

export interface Evidence {
  label: string
  value: string | null
  kind: "document" | "ground"
  doc_id: string | null
  doc_name: string | null
  doc_kind: string | null
  page: number | null
  sheet: string | null
  cell: string | null
  table: number | null
  row: number | null
  bbox: [number, number, number, number] | null
  caption: string | null
  snippet: string | null
  lat: number | null
  lon: number | null
  url: string | null
}

export interface Requirement {
  ref: string | null
  text: string | null
  basis: string
  status: "cross_checked" | "to_verify" | "n/a"
  rule_id: string | null
}

export interface Observation {
  id: string
  check_id: string
  category: Category
  severity: Severity
  title: string
  detail: string
  evidence: Evidence[]
  requirement: Requirement
  action: string
  subject: string | null
  chainage: number | null
  confidence: number
  status: Decision
  note: string
  wording: string | null
  remark?: string
  officer?: string
  decided_at?: string
  reply?: ConsultantReply
  cost?: OmissionCost | null
  impact?: { amount: number; how: string } | null
}

export interface OmissionCost {
  low: number
  high: number
  options: { structure: string; cost: number; item: string; rate: number; unit: string; how: string; doc_name: string }[]
}

export type ReplyPosition = "complied" | "partly_complied" | "not_agreed" | "clarified"

export interface ConsultantReply {
  position: ReplyPosition
  reply: string
  to_revision: number
  received_at: string
}

export type ComplianceOutcome =
  | "verified"
  | "not_borne_out"
  | "still_open"
  | "disputed"
  | "resolved_anyway"
  | "no_reply"
  | "resolved_without_reply"

export interface Compliance {
  from: { id: string; revision: number; label: string }
  to: { id: string; revision: number; label: string }
  replies: number
  counts: Partial<Record<ComplianceOutcome, number>>
  rows: {
    id: string
    check_id: string
    severity: Severity
    title: string
    chainage: number | null
    position: ReplyPosition | null
    reply: string
    still_found: boolean
    outcome: ComplianceOutcome
  }[]
}

export interface DocumentInfo {
  id: string
  name: string
  kind: string
  kind_label: string
  format: string
  sha256: string
  pages: number
  sheets: string[]
  tables: number
  tables_by_kind: Record<string, number>
  records: number
  unread_pages: number[]
  page_sizes: [number, number][]
  error_cells: number
  meta?: { ocr_pages?: number[] }
}

export interface CheckRun {
  check_id: string
  title: string
  category: Category
  examined: number
  flagged: number
  skipped_reason: string | null
}

export interface Mention {
  doc_id: string
  doc_name: string
  page: number | null
  sheet: string | null
  chainage: number | null
  span: string | null
}

export interface Entity {
  id: string
  scope: "proposed" | "existing"
  type: string
  label: string
  chainage: number | null
  mentions: Mention[]
}

export interface Crossing {
  kind: "waterway" | "railway" | "road"
  subtype: string
  name: string
  ref: string
  feature_id: string
  url: string
  chainage: number
  lon: number
  lat: number
  how: string
  status: "provided" | "missing" | "not_checked"
  matched: string | null
}

export interface GroundLine {
  kind: string
  subtype: string
  name: string
  coords: [number, number][]
}

export interface Place {
  name: string
  subtype: string
  lon: number
  lat: number
}

export interface CompletenessItem {
  kind: string
  label: string
  severity: Severity
  found: string | null
}

export interface GroundPolygon {
  id: string
  kind: "forest" | "protected_area" | "water_body"
  subtype: string
  name: string
  coords: [number, number][]
  holes: [number, number][][]
}

export interface Clearance {
  kind: "forest" | "protected_area" | "water_body"
  name: string
  feature_id: string
  chainage_from: number | null
  chainage_to: number | null
  length_m: number
  distance_m: number
  row_m: number
  corridor_area_ha: number
  mentioned_in_dpr: boolean
}

export interface ReviewResult {
  engine: { name: string; version: string }
  generated_at: string
  duration_s: number
  project: {
    name?: string
    nh_number?: string
    terrain?: string
    lanes?: number
    synthetic?: boolean
    dpr_date?: string
    dpr_date_from?: string
    start_chainage_m?: number
    end_chainage_m?: number
  }
  completeness: CompletenessItem[]
  documents: DocumentInfo[]
  coverage: {
    files: number
    pdf_pages: number
    pdf_pages_read: number
    sheets: number
    tables: number
    tables_understood: number
    records: number
    records_by_kind: Record<string, number>
    checks_run: number
    checks_skipped: number
    items_examined: number
    pdf_pages_ocr?: number
  }
  summary: {
    total: number
    by_severity: Partial<Record<Severity, number>>
    by_category: Partial<Record<Category, number>>
    omission_cost?: { crossings: number; low: number; high: number; share_of_estimate_high?: number } | null
    estimate?: { amount: number; items: number } | null
  }
  observations: Observation[]
  checks: CheckRun[]
  entities: Entity[]
  junctions: { chainage: number; label: string; doc_name: string }[]
  crossings: Crossing[]
  clearances?: Clearance[]
  takeoff?: {
    group: string
    thickness_from: string
    layer: string
    label: string
    thickness_mm: number
    quantity_cum: number
    area_sqm: number
    width_m: number | null
  }[]
  alignment: { name: string; start_chainage: number; length_m: number; points: [number, number][] } | null
  ground: {
    source?: string
    fetched_at?: string
    attribution?: string
    features?: number
    lines?: GroundLine[]
    polygons?: GroundPolygon[]
    places?: Place[]
    note?: string
  } | null
}

export interface ReviewRow {
  id: string
  project_id: string
  revision: number
  label: string
  status: "uploaded" | "running" | "done" | "failed"
  progress: number
  message: string
  created_at: string
  summary?: ReviewResult["summary"]
  result?: ReviewResult
}

export interface Project {
  id: string
  name: string
  particulars: Record<string, string | number | boolean>
  created_at: string
  reviews: ReviewRow[]
  log_check?: LogCheck
  decision_log?: {
    id: number
    observation_id: string
    status: Decision | "issued"
    remark: string
    officer: string
    decided_at: string
  }[]
}

export interface LogCheck {
  ok: boolean
  entries: number
  chained: number
  broken_at: number | null
  decided_at: string | null
  head: string | null
}

export interface Brief {
  id: string
  check_id: string
  severity: Severity
  title: string
  chainage: number | null
  status: Decision
  category: Category
}

export interface Comparison {
  from: { id: string; label: string; revision: number }
  to: { id: string; label: string; revision: number }
  resolved: Brief[]
  persisting: Brief[]
  /** Found again with different figures: the earlier title is in ``was``. */
  changed?: (Brief & { was: string; was_id: string })[]
  new: Brief[]
}

export interface Rule {
  id: string
  title: string
  target: string
  test: string
  severity: Severity
  status: "cross_checked" | "to_verify"
  action: string
  applies?: Record<string, string[] | number[]>
  in_force_from?: string | null
  in_force_to?: string | null
  clause: { code: string; ref: string; text: string }
}

export interface RulePack {
  rules: { pack: string; version: string; checked_on: string; rules: Rule[] }
  completeness: {
    pack: string
    version: string
    basis: { ref: string; status: string }
    required_documents: { kind: string; label: string; severity: Severity }[]
    main_report_sections: { label: string; pattern: string }[]
  }
}

export interface Language {
  code: string
  name: string
}

export interface Translation {
  observation_id: string
  lang: string
  language: string
  fields: { title: string; detail: string; action: string }
  accepted: boolean
  rejected: Record<string, string>
  note: string
}

export interface GraphStatus {
  enabled: boolean
  connected: boolean
  projects?: number
  reviews?: number
  findings?: number
  structures?: number
  error?: string
  last_error?: string | null
  last_sync?: string | null
}

export interface GraphNode {
  id: string
  type: "document" | "finding" | "check" | "structure"
  label: string
  ref: string
  severity?: Severity
  status?: Decision
  chainage?: number | null
}

export interface ReviewGraph {
  documents: { doc_id: string; name: string; kind: string; findings: number; serious: number; structures: number }[]
  structures: { entity_id: string; label: string; chainage: number | null; findings: number; documents: number }[]
  network: { nodes: GraphNode[]; edges: { from: string; to: string; type: string }[] }
}

export interface StructureTrace {
  label: string
  type: string
  chainage: number | null
  scope: string
  listed: { doc_id: string; name: string; page: number | null; sheet: string | null; row: number | null; span: string | null; chainage: number | null }[]
  findings: { id: string; check_id: string; severity: Severity; title: string; status: Decision }[]
  crossings: { kind: string; subtype: string; name: string; chainage: number }[]
}

export interface Insights {
  recurring_checks: { check_id: string; category: Category; projects: number; findings: number; serious: number; example: string }[]
  carried_over: {
    project_id: string
    project: string
    observation_id: string
    check_id: string
    severity: Severity
    title: string
    chainage: number | null
    status: Decision
    revisions: number
  }[]
  consultants: { consultant: string; projects: number; findings: number; repeated: string[] }[]
  clauses: { clause: string; status: string; findings: number; projects: number }[]
  scorecard?: {
    consultant: string
    projects: number
    submissions: number
    findings: number
    critical: number
    findings_per_submission: number
    carried: number
    not_borne_out: number
    omission_low: number
    omission_high: number
    estimate: number
    omission_share: number | null
  }[]
}

export interface AskSuggestion {
  id: string
  question: string
  scope: "review" | "all"
}

export interface AskAnswer {
  question: string
  source: "suggested" | "model"
  cypher: string
  columns: string[]
  rows: unknown[][]
  truncated: boolean
  answer: string
  answer_accepted: boolean
  answer_note: string
  note: string
}

export interface CheckFeedback {
  check_id: string
  category: Category
  accepted: number
  rejected: number
  referred: number
  decided: number
  projects: number
  precision: number | null
  needs_attention: boolean
  recent_rejections: { project: string; title: string; remark: string; officer: string; decided_at: string }[]
}

export interface Feedback {
  checks: CheckFeedback[]
  accepted: number
  rejected: number
  referred: number
  precision: number | null
}

export interface Services {
  version: string
  deployment: { render: boolean; service: string | null; commit: string | null; sign_in: boolean }
  storage: { projects: number; free_gb: number; total_gb: number }
  sarvam: { configured: boolean; translation: boolean; speech: boolean; ocr: boolean; ocr_max_pages: number | null; probe?: unknown }
  language_model: { configured: boolean; provider: string | null; probe?: unknown }
  graph: GraphStatus & { probe?: unknown }
  ground: { online: boolean }
  integration?: { configured: boolean; signed: boolean; delivered: number; failed: number; last_error: string | null; api_tokens: number }
}

export interface Health {
  ok: boolean
  version: string
  language_model: boolean
  language_model_provider: string | null
  languages: boolean
  graph: boolean
  ocr?: boolean
}

export interface BoardCard {
  id: string
  project_id: string
  review_id: string
  check_id: string
  category: Category
  severity: Severity
  title: string
  chainage: number | null
  status: Decision
  remark: string
  officer: string
  decided_at: string | null
  cost_low: number | null
  cost_high: number | null
  reply_position: ReplyPosition | null
}

export interface BoardProject {
  id: string
  name: string
  consultant: string | null
  nh_number: string | null
  review_id: string
  revision: number
  label: string
}

export interface Board {
  projects: BoardProject[]
  cards: BoardCard[]
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function send(path: string, init?: RequestInit): Promise<Response> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, init)
  } catch {
    throw new ApiError(0, "The review server did not answer. Start it with `dharatal serve`.")
  }
  if (!response.ok) {
    let message = `Request failed (${response.status})`
    try {
      const body = await response.json()
      if (typeof body.detail === "string") message = body.detail
    } catch {
      // keep the default message
    }
    throw new ApiError(response.status, message)
  }
  return response
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  return (await send(path, init)).json() as Promise<T>
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
})

export interface ProofCheck {
  check_id: string
  title: string
  category: Category
  examined: number
  skipped_reason: string | null
  clause: string | null
  clause_status: "cross_checked" | "to_verify" | "n/a" | null
  seeded: number
  detected: number
  located: number
  errors: string[]
  false_alarms: number
}

export type Proof =
  | { status: "running" | "idle" | "failed"; error: string | null }
  | {
      status: "done"
      seeds: number[]
      packages: number
      seeded_errors: number
      detected: number
      recall: number
      evidence_located: number
      false_alarms_on_clean: number
      errors_per_package: number
      review_seconds: [number, number] | null
      items_examined: [number, number] | null
      checks: ProofCheck[]
    }

export const api = {
  health: () => call<Health>("/health"),
  services: (probe = false) => call<Services>(`/services${probe ? "?probe=true" : ""}`),
  languages: () => call<{ enabled: boolean; provider: string | null; languages: Language[] }>("/languages"),
  translate: (rid: string, oid: string, lang: string) =>
    call<Translation>(`/reviews/${rid}/observations/${oid}/translation`, json({ lang })),
  speech: async (rid: string, oid: string, lang: string) =>
    (await send(`/reviews/${rid}/observations/${oid}/speech`, json({ lang }))).blob(),
  askSuggestions: (review?: string) =>
    call<{ enabled: boolean; free_questions: boolean; suggestions: AskSuggestion[] }>(
      `/ask/suggestions${review ? `?review=${review}` : ""}`,
    ),
  ask: (body: { review?: string; question?: string; suggestion?: string; lang?: string }) => call<AskAnswer>("/ask", json(body)),
  speak: async (text: string, lang: string) => (await send("/speech", json({ text, lang }))).blob(),
  transcribe: (audio: Blob, lang: string, english = false) => {
    const form = new FormData()
    form.append("file", audio, audio.type.includes("ogg") ? "remark.ogg" : audio.type.includes("mp4") ? "remark.m4a" : "remark.webm")
    form.append("lang", lang)
    if (english) form.append("english", "true")
    return call<{ transcript: string; language: string }>("/transcribe", { method: "POST", body: form })
  },
  projects: () => call<Project[]>("/projects"),
  board: () => call<Board>("/board"),
  project: (pid: string) => call<Project>(`/projects/${pid}`),
  createProject: (body: Record<string, unknown>) => call<Project>("/projects", json(body)),
  deleteProject: (pid: string) => call<{ ok: boolean }>(`/projects/${pid}`, { method: "DELETE" }),
  demo: () => call<Project>("/demo", { method: "POST" }),
  upload: (pid: string, files: File[], label: string) => {
    const form = new FormData()
    for (const file of files) form.append("files", file)
    if (label) form.append("label", label)
    return call<ReviewRow>(`/projects/${pid}/reviews`, { method: "POST", body: form })
  },
  review: (rid: string) => call<ReviewRow>(`/reviews/${rid}`),
  status: (rid: string) => call<ReviewRow>(`/reviews/${rid}/status`),
  decide: (rid: string, body: { observation_ids: string[]; status: Decision; remark: string; officer: string }) =>
    call<{ decisions: { observation_id: string; status: Decision; remark: string; officer: string; decided_at: string }[] }>(
      `/reviews/${rid}/decisions`,
      json(body),
    ),
  compare: (rid: string, other: string) => call<Comparison>(`/reviews/${rid}/compare/${other}`),
  compliance: (rid: string, earlier: string) => call<Compliance>(`/reviews/${rid}/compliance/${earlier}`),
  uploadReplies: (rid: string, file: File) => {
    const form = new FormData()
    form.append("file", file)
    return call<{ imported: number; unknown: number; by_position: Partial<Record<ReplyPosition, number>> }>(
      `/reviews/${rid}/replies`,
      { method: "POST", body: form },
    )
  },
  wording: (rid: string, oid: string) =>
    call<{ accepted: boolean; wording: string | null; reason: string }>(
      `/reviews/${rid}/observations/${oid}/wording`,
      { method: "POST" },
    ),
  keepWording: (rid: string, oid: string, text: string) =>
    call<{ observation_id: string; wording: string | null }>(`/reviews/${rid}/observations/${oid}/wording`, {
      method: "PUT",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ text }),
    }),
  rules: () => call<RulePack>("/rules"),
  proof: () => call<Proof>("/proof"),
  feedback: () => call<Feedback>("/feedback"),
  graphStatus: () => call<GraphStatus>("/graph/status"),
  graphSync: () => call<GraphStatus & { reviews: number }>("/graph/sync", { method: "POST" }),
  insights: () => call<Insights>("/graph/insights"),
  reviewGraph: (rid: string) => call<ReviewGraph>(`/reviews/${rid}/graph`),
  structure: (rid: string, entityId: string) => call<StructureTrace>(`/reviews/${rid}/structures/${encodeURIComponent(entityId)}`),
  pageUrl: (rid: string, docId: string, page: number) => `/api/reviews/${rid}/pages/${docId}/${page}.png`,
  exportUrl: (rid: string, kind: "register.xlsx" | "letter.docx" | "note.docx" | "site-visit.docx" | "result.json" | "findings.kml", lang?: string) =>
    `/api/reviews/${rid}/export/${kind}${lang && lang !== "en-IN" ? `?lang=${encodeURIComponent(lang)}` : ""}`,
  issueUrl: (rid: string, officer: string) =>
    `/api/reviews/${rid}/export/letter.docx?issue=true&officer=${encodeURIComponent(officer)}`,
}
