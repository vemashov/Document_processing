import { useEffect, useState } from 'react'
import { api } from '../api'
import type { DiagnosticRequest, DocumentItem } from '../types'
import { formatDate, Icon, Modal, Spinner } from '../components/ui'

export default function DiagnosticsPage({ documents }: { documents: DocumentItem[] }) {
  const [items, setItems] = useState<DiagnosticRequest[]>([])
  const [detail, setDetail] = useState<any | null>(null)
  const [loading, setLoading] = useState(true)
  const [status, setStatus] = useState('')
  const [source, setSource] = useState('')
  const [warning, setWarning] = useState('')
  const [documentId, setDocumentId] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')

  const load = async () => {
    const params = new URLSearchParams()
    if (status) params.set('status', status)
    if (source) params.set('source', source)
    if (warning === 'rewrite') params.set('rewrite_warning', 'true')
    if (warning === 'citation') params.set('citation_warning', 'true')
    if (documentId) params.set('document_id', documentId)
    if (dateFrom) params.set('date_from', new Date(dateFrom).toISOString())
    if (dateTo) params.set('date_to', new Date(dateTo + 'T23:59:59').toISOString())
    const query = params.size ? `?${params}` : ''
    setItems(await api.diagnosticRequests(query))
    setLoading(false)
  }
  useEffect(() => { void load() }, [status, source, warning, documentId, dateFrom, dateTo])

  return <div className="page diagnostics-page">
    <header className="page-header"><div><span className="eyebrow">Observability</span><h1>Диагностика</h1><p>Каждый этап одного production RAG-запроса, от rewrite до citations.</p></div><button className="button secondary desktop-action" onClick={() => void load()}><Icon name="refresh" /> Обновить</button></header>
    <div className="filter-bar"><select value={status} onChange={(e) => setStatus(e.target.value)}><option value="">Все статусы</option><option value="answered">Answered</option><option value="insufficient">Insufficient</option><option value="error">Error</option></select><select value={source} onChange={(e) => setSource(e.target.value)}><option value="">Chat + Evaluation</option><option value="chat">Chat</option><option value="evaluation">Evaluation</option></select><select value={warning} onChange={(e) => setWarning(e.target.value)}><option value="">Все предупреждения</option><option value="rewrite">Rewrite warning</option><option value="citation">Citation warning</option></select><select value={documentId} onChange={(e) => setDocumentId(e.target.value)}><option value="">Все документы</option>{documents.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select><input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} aria-label="С даты" /><input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} aria-label="По дату" /></div>
    {loading ? <div className="page-loading"><Spinner /></div> : items.length === 0 ? <div className="empty-state"><h3>Запросов пока нет</h3><p>Задайте вопрос в чате или запустите набор оценки.</p></div> : <div className="diagnostics-table-wrap"><table className="diagnostics-table"><thead><tr><th>Время</th><th>Источник</th><th>Вопрос</th><th>Статус</th><th>Фрагменты</th><th>Время</th><th>Модель</th></tr></thead><tbody>{items.map((item) => <tr key={item.id} className="clickable-row" onClick={() => void api.diagnosticRequest(item.id).then(setDetail)}><td>{formatDate(item.started_at)}</td><td>{item.source_type}</td><td className="question-cell">{item.question_preview}{(item.rewrite_warning || item.citation_warning) ? <span className="warning-dot" title="Есть предупреждение" /> : null}</td><td><span className={`log-status ${item.status}`}>{item.status}</span>{item.insufficient_reason && <small className="block-note">{item.insufficient_reason}</small>}</td><td>{item.found_chunks} / {item.used_chunks}</td><td>{(item.total_ms / 1000).toFixed(1)} с</td><td>{item.llm_model}</td></tr>)}</tbody></table></div>}
    {detail && <Modal title={`Запрос ${detail.log.id.slice(0, 8)}`} onClose={() => setDetail(null)} wide><div className="diagnostic-detail">
      <section><h3>Вопросы и rewrite</h3><div className="query-compare"><div><span>Исходный</span><p>{detail.audit.original_question}</p></div><div><span>Standalone</span><p>{detail.audit.standalone_query || '—'}</p></div></div>{detail.audit.rewrite_error && <div className="inline-alert error">{detail.audit.rewrite_error} · fallback на исходный вопрос</div>}{detail.audit.rewrite_warnings.map((w: any, i: number) => <div className="inline-alert" key={i}><Icon name="alert" size={16} />{w.message}</div>)}</section>
      <section><h3>Итог и тайминги</h3><div className="metric-cards"><div><strong>{detail.audit.outcome_status}</strong><span>Статус</span></div><div><strong>{detail.log.retrieval_ms.toFixed(0)} мс</strong><span>Retrieval</span></div><div><strong>{detail.log.generation_ms.toFixed(0)} мс</strong><span>Generation + rewrite</span></div><div><strong>{detail.audit.llm_called ? 'Да' : 'Нет'}</strong><span>Финальный LLM-вызов</span></div></div>{detail.audit.insufficient_reason && <p>Insufficient reason: <code>{detail.audit.insufficient_reason}</code></p>}{detail.log.error && <div className="inline-alert error">{detail.audit.error_stage}: {detail.log.error} · retryable={String(detail.audit.retryable)}</div>}</section>
      <section><h3>Кандидаты <span className="muted">top {detail.candidates.length}</span></h3><div className="candidate-table-wrap"><table className="diagnostics-table"><thead><tr><th>#</th><th>Документ</th><th>Score</th><th>Этапы</th><th>Причина</th></tr></thead><tbody>{detail.candidates.map((c: any) => <tr key={c.id}><td>{c.original_rank}</td><td>{c.document_name}<small className="block-note">v{c.document_version}{c.page ? ` · стр. ${c.page}` : ''}{c.heading ? ` · ${c.heading}` : ''}</small><details><summary>Preview</summary>{c.preview}</details></td><td>{c.raw_score.toFixed(4)}</td><td><span className={c.passed_threshold ? 'stage-pass' : 'stage-fail'}>threshold</span><span className={c.passed_dedup ? 'stage-pass' : 'stage-fail'}>dedup</span><span className={c.in_top_k ? 'stage-pass' : 'stage-fail'}>top_k</span><span className={c.in_context ? 'stage-pass' : 'stage-fail'}>context</span>{c.cited ? <span className="stage-pass">cited</span> : null}</td><td>{c.rejection_reason || '—'}</td></tr>)}</tbody></table></div><p className="help-text">Векторов найдено: {detail.audit.found_candidates}; threshold: {detail.audit.threshold_candidates}; после dedup: {detail.audit.dedup_candidates}; в контексте: {detail.audit.context_candidates}; размер: {detail.audit.context_chars} символов.</p></section>
      <section><h3>Citations</h3><p>Raw: {JSON.stringify(detail.audit.raw_citations)} · Valid: {JSON.stringify(detail.audit.valid_citations)} · Removed: {JSON.stringify(detail.audit.removed_citations)}</p><p className="help-text">Валидная citation подтверждает существование источника, но не семантическую верность ответа.</p><h4>Raw model answer</h4><pre className="raw-answer">{detail.audit.raw_answer || 'LLM для финального ответа не вызывалась'}</pre><h4>Final answer</h4><pre className="raw-answer">{detail.audit.final_answer}</pre></section>
      <section><h3>Snapshot конфигурации</h3><pre className="raw-answer">{JSON.stringify(detail.audit.config_snapshot, null, 2)}</pre><p className="help-text">Prompt SHA-256: {detail.audit.config_snapshot.system_prompt_sha256} · app {detail.audit.config_snapshot.app_version}</p></section>
    </div></Modal>}
  </div>
}
