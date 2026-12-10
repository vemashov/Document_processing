import { useRef, useState } from 'react'
import type { DragEvent } from 'react'
import { api, ApiError } from '../api'
import type { DocumentItem, DuplicateMatch, UploadProgress } from '../types'
import { formatBytes, formatDate, Icon, Modal, Spinner } from '../components/ui'

const statusLabels = { uploaded: 'Загружен', processing: 'Обрабатывается', ready: 'Готов', error: 'Ошибка' }

type DuplicateChoice = { action: 'new_version' | 'replace' | 'cancel'; existingDocumentId: string }

export default function DocumentsPage({ documents, refresh }: { documents: DocumentItem[]; refresh: () => Promise<void> }) {
  const input = useRef<HTMLInputElement>(null)
  const resolver = useRef<((choice: DuplicateChoice) => void) | null>(null)
  const [dragging, setDragging] = useState(false)
  const [uploads, setUploads] = useState<UploadProgress[]>([])
  const [duplicate, setDuplicate] = useState<{ file: File; data: DuplicateMatch; selectedId: string } | null>(null)
  const [metadata, setMetadata] = useState<DocumentItem | null>(null)
  const [text, setText] = useState<{ name: string; text: string } | null>(null)
  const [textLoading, setTextLoading] = useState(false)
  const [deleting, setDeleting] = useState<DocumentItem | null>(null)
  const [actionError, setActionError] = useState('')

  const updateUpload = (name: string, update: Partial<UploadProgress>) => {
    setUploads((items) => items.map((item) => item.name === name ? { ...item, ...update } : item))
  }

  const uploadOne = async (file: File) => {
    setUploads((items) => [...items.filter((item) => item.name !== file.name), { name: file.name, progress: 0, state: 'uploading' }])
    let duplicateChoice: DuplicateChoice | undefined
    try {
      try {
        await api.upload([file], (progress) => updateUpload(file.name, { progress }))
      } catch (error) {
        if (!(error instanceof ApiError) || error.status !== 409) throw error
        const detail = error.detail as { duplicates: DuplicateMatch[] }
        const data = detail.duplicates[0]
        duplicateChoice = await new Promise<DuplicateChoice>((resolve) => {
          resolver.current = resolve
          setDuplicate({ file, data, selectedId: data.matches[0].id })
        })
        if (duplicateChoice.action === 'cancel') {
          updateUpload(file.name, { state: 'done', progress: 0, error: 'Загрузка отменена' })
          return
        }
        updateUpload(file.name, { state: 'uploading', progress: 0 })
        await api.upload([file], (progress) => updateUpload(file.name, { progress }), {
          action: duplicateChoice.action,
          existingDocumentId: duplicateChoice.existingDocumentId,
        })
      }
      updateUpload(file.name, { state: 'done', progress: 100 })
      await refresh()
    } catch (error) {
      const message = error instanceof ApiError && typeof error.detail === 'string' ? error.detail : 'Не удалось загрузить файл'
      updateUpload(file.name, { state: 'error', error: message })
    }
  }

  const handleFiles = async (files: File[]) => {
    if (!files.length) return
    for (const file of files) await uploadOne(file)
  }

  const drop = (event: DragEvent) => {
    event.preventDefault()
    setDragging(false)
    void handleFiles(Array.from(event.dataTransfer.files))
  }

  const resolveDuplicate = (action: DuplicateChoice['action']) => {
    if (!duplicate) return
    resolver.current?.({ action, existingDocumentId: duplicate.selectedId })
    resolver.current = null
    setDuplicate(null)
  }

  const showText = async (document: DocumentItem) => {
    setTextLoading(true)
    setActionError('')
    try {
      setText(await api.documentText(document.id))
    } catch (error) {
      setActionError(error instanceof ApiError && typeof error.detail === 'string' ? error.detail : 'Не удалось получить текст')
    } finally {
      setTextLoading(false)
    }
  }

  const reprocess = async (document: DocumentItem) => {
    setActionError('')
    try {
      await api.reprocess(document.id)
      await refresh()
    } catch {
      setActionError('Не удалось запустить обработку')
    }
  }

  const remove = async () => {
    if (!deleting) return
    try {
      await api.deleteDocument(deleting.id)
      setDeleting(null)
      await refresh()
    } catch {
      setActionError('Не удалось удалить документ')
      setDeleting(null)
    }
  }

  return <div className="page documents-page">
    <header className="page-header">
      <div><span className="eyebrow">База знаний</span><h1>Документы</h1><p>Загрузите материалы, чтобы задавать по ним вопросы.</p></div>
      <button className="button primary desktop-action" onClick={() => input.current?.click()}><Icon name="plus" /> Добавить документы</button>
    </header>

    <section
      className={`upload-zone ${dragging ? 'dragging' : ''}`}
      onDragOver={(event) => { event.preventDefault(); setDragging(true) }}
      onDragLeave={() => setDragging(false)}
      onDrop={drop}
      onClick={() => input.current?.click()}
      onKeyDown={(event) => event.key === 'Enter' && input.current?.click()}
      role="button"
      tabIndex={0}
      aria-label="Загрузить документы"
    >
      <input ref={input} type="file" multiple accept=".pdf,.docx,.txt,.md,.markdown" hidden onChange={(event) => { void handleFiles(Array.from(event.target.files || [])); event.target.value = '' }} />
      <span className="upload-icon"><Icon name="upload" size={26} /></span>
      <div><strong>Перетащите файлы сюда</strong><p>или нажмите, чтобы выбрать на компьютере</p></div>
      <span className="upload-formats">PDF · DOCX · TXT · MD</span>
    </section>

    {uploads.length > 0 && <section className="upload-list" aria-live="polite">
      {uploads.map((item) => <div className="upload-row" key={item.name}>
        <div className="upload-row-top"><span>{item.name}</span><span className={item.state === 'error' ? 'text-error' : ''}>{item.error || (item.state === 'done' ? 'Передан в обработку' : `${item.progress}%`)}</span></div>
        {item.state === 'uploading' && <div className="progress-track"><span style={{ width: `${item.progress}%` }} /></div>}
      </div>)}
    </section>}
    {actionError && <div className="inline-alert error"><Icon name="alert" />{actionError}</div>}
    {textLoading && <div className="inline-alert"><Spinner small /> Получаем извлечённый текст…</div>}

    <section className="library-section">
      <div className="section-heading"><h2>Библиотека</h2><span>{documents.length} {documents.length === 1 ? 'документ' : 'документов'}</span></div>
      {documents.length === 0 ? <div className="empty-state"><span className="empty-icon"><Icon name="docs" size={28} /></span><h3>Библиотека пока пуста</h3><p>Добавьте PDF или Markdown — после индексации документы будут доступны в чате.</p></div> : <div className="document-table-wrap"><table className="document-table"><thead><tr><th>Название</th><th>Статус</th><th>Версия</th><th>Фрагменты</th><th>Загружен</th><th><span className="sr-only">Действия</span></th></tr></thead><tbody>
        {documents.map((document) => <tr key={document.id}>
          <td data-label="Название"><div className="document-name"><span className={`file-badge ${document.format}`}>{document.format.toUpperCase()}</span><div><strong>{document.name}</strong><span>{formatBytes(document.size)}{!document.active && ' · предыдущая версия'}</span></div></div>{document.error && <div className="document-error">{document.error}</div>}</td>
          <td data-label="Статус"><span className={`status-badge ${document.status}`}>{document.status === 'processing' && <Spinner small />}{statusLabels[document.status]}</span></td>
          <td data-label="Версия">v{document.version}</td>
          <td data-label="Фрагменты">{document.chunk_count}</td>
          <td data-label="Загружен"><span className="date-cell">{formatDate(document.created_at)}</span></td>
          <td><div className="row-actions">
            <button className="icon-button" title="Метаданные" aria-label={`Метаданные ${document.name}`} onClick={() => setMetadata(document)}><Icon name="info" size={18} /></button>
            <button className="icon-button" title="Извлечённый текст" aria-label={`Текст ${document.name}`} onClick={() => void showText(document)} disabled={!document.processed_at}><Icon name="text" size={18} /></button>
            <button className="icon-button" title="Повторить обработку и переиндексировать" aria-label={`Переиндексировать ${document.name}`} onClick={() => void reprocess(document)} disabled={document.status === 'processing'}><Icon name="refresh" size={18} /></button>
            <button className="icon-button danger" title="Удалить" aria-label={`Удалить ${document.name}`} onClick={() => setDeleting(document)}><Icon name="trash" size={18} /></button>
          </div></td>
        </tr>)}
      </tbody></table></div>}
    </section>

    {duplicate && <Modal title="Этот документ уже загружен" onClose={() => resolveDuplicate('cancel')}>
      <p className="modal-description">Содержимое файла <strong>{duplicate.file.name}</strong> совпадает с существующим документом. Выберите исходный документ и действие.</p>
      <div className="duplicate-list">{duplicate.data.matches.map((match) => <label className={`radio-card ${duplicate.selectedId === match.id ? 'selected' : ''}`} key={match.id}><input type="radio" name="duplicate" checked={duplicate.selectedId === match.id} onChange={() => setDuplicate({ ...duplicate, selectedId: match.id })} /><span><strong>{match.name}</strong><small>Версия {match.version} · {statusLabels[match.status]}</small></span></label>)}</div>
      <div className="duplicate-actions"><button className="button primary" onClick={() => resolveDuplicate('new_version')}>Создать новую версию</button><button className="button secondary" onClick={() => resolveDuplicate('replace')}>Заменить документ</button><button className="button ghost" onClick={() => resolveDuplicate('cancel')}>Отмена</button></div>
      <p className="help-text">До успешной индексации новой версии текущая останется доступной для поиска. При замене прежняя версия после успеха удаляется.</p>
    </Modal>}

    {metadata && <Modal title="Метаданные документа" onClose={() => setMetadata(null)}>
      <dl className="metadata-grid"><div><dt>Название</dt><dd>{metadata.name}</dd></div><div><dt>Формат</dt><dd>{metadata.format.toUpperCase()}</dd></div><div><dt>Размер</dt><dd>{formatBytes(metadata.size)}</dd></div><div><dt>Версия</dt><dd>{metadata.version}</dd></div><div><dt>Статус</dt><dd>{statusLabels[metadata.status]}</dd></div><div><dt>Фрагментов</dt><dd>{metadata.chunk_count}</dd></div><div><dt>Дата загрузки</dt><dd>{formatDate(metadata.created_at)}</dd></div><div><dt>SHA-256</dt><dd className="hash-value">{metadata.sha256}</dd></div></dl>
    </Modal>}

    {text && <Modal title={`Извлечённый текст — ${text.name}`} onClose={() => setText(null)} wide><pre className="extracted-text">{text.text}</pre></Modal>}

    {deleting && <Modal title="Удалить документ?" onClose={() => setDeleting(null)}>
      <p className="modal-description"><strong>{deleting.name}</strong> (версия {deleting.version}) и все связанные фрагменты будут удалены. Документ больше не будет использоваться в ответах.</p>
      <div className="modal-actions"><button className="button danger-button" onClick={() => void remove()}>Удалить</button><button className="button secondary" onClick={() => setDeleting(null)}>Отмена</button></div>
    </Modal>}
  </div>
}
