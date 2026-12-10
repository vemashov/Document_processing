export type DocumentStatus = 'uploaded' | 'processing' | 'ready' | 'error'

export interface DocumentItem {
  id: string
  family_id: string
  name: string
  format: string
  size: number
  sha256: string
  version: number
  status: DocumentStatus
  error: string | null
  active: boolean
  chunk_count: number
  created_at: string
  updated_at: string
  processed_at: string | null
}

export interface Source {
  citation: number
  chunk_id: string
  document_id: string
  document_name: string
  version: number
  page: number | null
  heading: string | null
  quote: string
  text: string
  position: number
  score: number
}

export interface Message {
  id: string
  conversation_id: string
  role: 'user' | 'assistant'
  content: string
  sources: Source[]
  status: 'done' | 'insufficient' | 'error'
  error: string | null
  standalone_question: string | null
  created_at: string
}

export interface Conversation {
  id: string
  title: string
  document_ids: string[]
  created_at: string
  updated_at: string
}

export interface ConversationDetail extends Conversation {
  messages: Message[]
}

export interface Settings {
  llm_provider: 'zai' | 'kimi' | 'openai'
  llm_model: string
  llm_base_url: string
  temperature: number
  reasoning_effort: 'low' | 'high' | 'max'
  thinking_enabled: boolean
  embedding_provider: 'local' | 'openai'
  embedding_model: string
  embedding_base_url: string
  retrieval_top_k: number
  similarity_threshold: number
  chunk_size: number
  chunk_overlap: number
  max_context_chars: number
  max_answer_tokens: number
  history_messages: number
  request_timeout_seconds: number
  secrets: { llm: boolean; embedding: boolean }
}

export interface Diagnostic {
  id: string
  started_at: string
  retrieval_ms: number
  generation_ms: number
  found_chunks: number
  used_chunks: number
  llm_model: string
  embedding_model: string
  prompt_tokens: number | null
  completion_tokens: number | null
  cost: number | null
  status: string
  error: string | null
}

export interface DuplicateMatch {
  file_name: string
  matches: DocumentItem[]
}

export interface UploadProgress {
  name: string
  progress: number
  state: 'uploading' | 'processing' | 'done' | 'error'
  error?: string
}

export interface EvaluationCase {
  id: string
  question: string
  expected_answer: string
  should_answer: boolean
  expected_document_ids: string[]
  expected_chunk_ids: string[]
  expected_pages: number[]
  expected_source_locator: string | null
  tags: string[]
  notes: string
  enabled: boolean
}
export interface EvaluationDataset {
  id: string
  name: string
  description: string
  version: number
  case_count?: number
  enabled_count?: number
  cases: EvaluationCase[]
}
export interface EvaluationResult {
  id: string
  case_id: string
  request_id: string | null
  question: string
  standalone_query: string | null
  status: 'answered' | 'insufficient' | 'error'
  answer: string
  expected_answer: string
  should_answer: boolean
  insufficient_reason: string | null
  error: string | null
  metrics: { document_hit_at_k: boolean | null; source_hit_at_k: boolean | null; citation_hit: boolean | null }
  source_quality: string | null
  answer_quality: string | null
  groundedness: string | null
  review_comment: string
  reviewed: boolean
  total_ms: number
  prompt_tokens: number | null
  completion_tokens: number | null
  tags: string[]
}
export interface EvaluationRunDetail {
  run: { id: string; dataset_id: string; dataset_name: string; dataset_version: number; status: string; total: number; completed: number; errors: number; created_at: string; config_snapshot: any }
  results: EvaluationResult[]
  summary: any
}
export interface DiagnosticRequest {
  id: string
  started_at: string
  source_type: string
  question_preview: string
  status: string
  found_chunks: number
  used_chunks: number
  total_ms: number
  llm_model: string
  rewrite_warning: number
  citation_warning: number
  insufficient_reason: string | null
  error: string | null
}
