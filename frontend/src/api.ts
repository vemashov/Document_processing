import type {
  Conversation,
  ConversationDetail,
  Diagnostic,
  DocumentItem,
  EvaluationDataset,
  EvaluationRunDetail,
  DiagnosticRequest,
  Message,
  Settings,
} from './types'

const API = '/api'

export class ApiError extends Error {
  status: number
  detail: unknown

  constructor(status: number, detail: unknown) {
    const message = typeof detail === 'string' ? detail : 'Не удалось выполнить запрос'
    super(message)
    this.status = status
    this.detail = detail
  }
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API}${path}`, options)
  if (!response.ok) {
    let detail: unknown = 'Ошибка соединения с сервером'
    try {
      detail = (await response.json()).detail
    } catch {
      // Ответ без JSON заменяется понятным сообщением.
    }
    throw new ApiError(response.status, detail)
  }
  if (response.status === 204) return undefined as T
  return response.json()
}

export const api = {
  documents: () => request<DocumentItem[]>('/documents'),
  upload: (
    files: File[],
    onProgress: (value: number) => void,
    duplicate?: { action: string; existingDocumentId: string },
  ): Promise<{ documents: { id: string }[]; cancelled: boolean }> =>
    new Promise((resolve, reject) => {
      const form = new FormData()
      files.forEach((file) => form.append('files', file))
      if (duplicate) {
        form.append('duplicate_action', duplicate.action)
        form.append('existing_document_id', duplicate.existingDocumentId)
      }
      const xhr = new XMLHttpRequest()
      xhr.open('POST', `${API}/documents/upload`)
      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable) onProgress(Math.round((event.loaded / event.total) * 100))
      }
      xhr.onload = () => {
        let payload: any
        try {
          payload = JSON.parse(xhr.responseText)
        } catch {
          reject(new ApiError(xhr.status, 'Некорректный ответ сервера'))
          return
        }
        if (xhr.status >= 200 && xhr.status < 300) resolve(payload)
        else reject(new ApiError(xhr.status, payload.detail))
      }
      xhr.onerror = () => reject(new ApiError(0, 'Сервер недоступен'))
      xhr.send(form)
    }),
  reprocess: (id: string) => request(`/documents/${id}/reprocess`, { method: 'POST' }),
  deleteDocument: (id: string) => request<void>(`/documents/${id}`, { method: 'DELETE' }),
  documentText: (id: string) => request<{ name: string; text: string }>(`/documents/${id}/text`),
  conversations: () => request<Conversation[]>('/conversations'),
  conversation: (id: string) => request<ConversationDetail>(`/conversations/${id}`),
  createConversation: (documentIds: string[] = []) =>
    request<Conversation>('/conversations', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ document_ids: documentIds }),
    }),
  updateConversation: (id: string, data: { title?: string; document_ids?: string[] }) =>
    request<Conversation>(`/conversations/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  deleteConversation: (id: string) => request<void>(`/conversations/${id}`, { method: 'DELETE' }),
  settings: () => request<Settings>('/settings'),
  saveSettings: (settings: Settings) =>
    request<Settings>('/settings', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(settings),
    }),
  resetSettings: () => request<Settings>('/settings/reset', { method: 'POST' }),
  testConnection: (kind: 'llm' | 'embedding') =>
    request<{ ok: boolean; message: string }>(`/settings/test?kind=${kind}`, { method: 'POST' }),
  diagnostics: () => request<Diagnostic[]>('/diagnostics'),
  diagnosticRequests: (query = '') => request<DiagnosticRequest[]>(`/diagnostics/requests${query}`),
  diagnosticRequest: (id: string) => request<any>(`/diagnostics/requests/${id}`),
  evaluationDatasets: () => request<EvaluationDataset[]>('/evaluation/datasets'),
  evaluationDataset: (id: string) => request<EvaluationDataset>(`/evaluation/datasets/${id}`),
  createDataset: (data: { name: string; description: string }) => request<EvaluationDataset>('/evaluation/datasets', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }),
  updateDataset: (id: string, data: { name: string; description: string }) => request<EvaluationDataset>(`/evaluation/datasets/${id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }),
  deleteDataset: (id: string) => request<void>(`/evaluation/datasets/${id}`, { method: 'DELETE' }),
  duplicateDataset: (id: string) => request<EvaluationDataset>(`/evaluation/datasets/${id}/duplicate`, { method: 'POST' }),
  saveCase: (datasetId: string, data: any, caseId?: string) => request(caseId ? `/evaluation/cases/${caseId}` : `/evaluation/datasets/${datasetId}/cases`, { method: caseId ? 'PATCH' : 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }),
  deleteCase: (id: string) => request<void>(`/evaluation/cases/${id}`, { method: 'DELETE' }),
  importDataset: async (id: string, file: File, partial = false) => {
    const form = new FormData(); form.append('file', file); form.append('allow_partial', String(partial))
    const response = await fetch(`/api/evaluation/datasets/${id}/import`, { method: 'POST', body: form })
    const payload = await response.json()
    if (!response.ok) throw new ApiError(response.status, payload.detail)
    return payload
  },
  startEvaluation: (dataset_id: string) => request<EvaluationRunDetail>('/evaluation/runs', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ dataset_id, confirmed: true }) }),
  evaluationRuns: () => request<any[]>('/evaluation/runs'),
  evaluationRun: (id: string) => request<EvaluationRunDetail>(`/evaluation/runs/${id}`),
  cancelEvaluation: (id: string) => request(`/evaluation/runs/${id}/cancel`, { method: 'POST' }),
  retryEvaluation: (id: string) => request<EvaluationRunDetail>(`/evaluation/runs/${id}/retry-errors`, { method: 'POST' }),
  reviewResult: (id: string, data: any) => request(`/evaluation/results/${id}/review`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }),
  compareEvaluations: (left: string, right: string) => request<any>(`/evaluation/compare?left=${left}&right=${right}`),
  feedback: (messageId: string, data: { rating: 'up' | 'down'; reasons: string[]; comment: string }) =>
    request(`/messages/${messageId}/feedback`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
}

export async function ask(
  conversationId: string,
  question: string,
  documentIds: string[],
  onStatus: (status: 'search' | 'generation') => void,
): Promise<Message> {
  const response = await fetch(`${API}/conversations/${conversationId}/ask`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, document_ids: documentIds }),
  })
  if (!response.ok || !response.body) {
    const payload = await response.json().catch(() => ({ detail: 'Не удалось задать вопрос' }))
    throw new ApiError(response.status, payload.detail)
  }
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let answer: Message | null = null
  let streamError: string | null = null
  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split('\n')
    buffer = lines.pop() || ''
    for (const line of lines) {
      if (!line.trim()) continue
      const event = JSON.parse(line)
      if (event.type === 'status') onStatus(event.status)
      if (event.type === 'done') answer = event.message
      if (event.type === 'error') streamError = event.message
    }
  }
  if (streamError) throw new Error(streamError)
  if (!answer) throw new Error('Сервер завершил ответ без результата')
  return answer
}
