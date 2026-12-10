import { useEffect, useRef, useState } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'
import { api, ask } from '../api'
import type { Conversation, ConversationDetail, DocumentItem, Message, Source } from '../types'
import { formatDate, Icon, Modal, Spinner } from '../components/ui'

const feedbackReasons: [string, string][] = [
  ['incorrect', 'Неверный ответ'],
  ['document_not_found', 'Не найден нужный документ'],
  ['wrong_source', 'Неправильный источник'],
  ['incomplete', 'Неполный ответ'],
  ['off_topic', 'Ответ не по существу'],
  ['hallucination', 'Система выдумала информацию'],
]

function AnswerText({ message }: { message: Message }) {
  const parts = message.content.split(/(\[\d+\])/g)
  return <div className="answer-text">{parts.map((part, index) => {
    const match = part.match(/^\[(\d+)\]$/)
    if (!match) return <span key={index}>{part}</span>
    const citation = Number(match[1])
    if (!message.sources.some((source) => source.citation === citation)) return <span key={index}>{part}</span>
    return <a className="citation" key={index} href={`#source-${message.id}-${citation}`} aria-label={`Источник ${citation}`}>{part}</a>
  })}</div>
}

function SourceCard({ source, messageId }: { source: Source; messageId: string }) {
  return <article className="source-card" id={`source-${messageId}-${source.citation}`}>
    <div className="source-number">{source.citation}</div>
    <div className="source-body">
      <strong>{source.document_name}</strong>
      <span className="source-location">Версия {source.version}{source.page !== null && ` · страница ${source.page}`}{source.heading && ` · ${source.heading}`}</span>
      <blockquote>{source.quote}</blockquote>
      <details><summary>Показать полный фрагмент</summary><p>{source.text}</p></details>
    </div>
  </article>
}

function Feedback({ message }: { message: Message }) {
  const [rating, setRating] = useState<'up' | 'down' | null>(null)
  const [reasons, setReasons] = useState<string[]>([])
  const [comment, setComment] = useState('')
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState(false)

  const save = async (nextRating: 'up' | 'down') => {
    setRating(nextRating)
    setError(false)
    if (nextRating === 'down') {
      setSaved(false)
      return
    }
    try {
      await api.feedback(message.id, { rating: nextRating, reasons: [], comment: '' })
      setSaved(true)
    } catch {
      setError(true)
    }
  }
  const submitNegative = async () => {
    try {
      await api.feedback(message.id, { rating: 'down', reasons, comment })
      setSaved(true)
      setError(false)
    } catch {
      setError(true)
    }
  }
  return <div className="feedback">
    <div className="feedback-buttons"><span>{saved ? 'Спасибо за оценку' : 'Ответ был полезен?'}</span><button className={rating === 'up' ? 'selected' : ''} onClick={() => void save('up')} aria-label="Полезно" title="Полезно"><Icon name="thumbUp" size={17} /></button><button className={rating === 'down' ? 'selected' : ''} onClick={() => void save('down')} aria-label="Не полезно" title="Не полезно"><Icon name="thumbDown" size={17} /></button></div>
    {rating === 'down' && !saved && <div className="negative-feedback"><p>Что пошло не так? <span>Необязательно</span></p><div className="reason-grid">{feedbackReasons.map(([value, label]) => <label key={value}><input type="checkbox" checked={reasons.includes(value)} onChange={() => setReasons((items) => items.includes(value) ? items.filter((item) => item !== value) : [...items, value])} />{label}</label>)}</div><textarea value={comment} onChange={(event) => setComment(event.target.value)} placeholder="Комментарий (необязательно)" rows={2} /><button className="button secondary small" onClick={() => void submitNegative()}>Отправить отзыв</button></div>}
    {error && <span className="text-error">Не удалось сохранить оценку</span>}
  </div>
}

function AssistantMessage({ message }: { message: Message }) {
  return <div className={`message assistant-message ${message.status}`}>
    <div className="message-avatar"><Icon name="book" size={18} /></div>
    <div className="message-content">
      {message.status === 'insufficient' && <div className="insufficient-label"><Icon name="info" size={16} /> Недостаточно информации</div>}
      <AnswerText message={message} />
      {message.sources.length > 0 && <section className="sources"><h4>Источники <span>{message.sources.length}</span></h4>{message.sources.map((source) => <SourceCard key={source.chunk_id} source={source} messageId={message.id} />)}</section>}
      {message.status !== 'error' && <Feedback message={message} />}
    </div>
  </div>
}

export default function ChatPage({ documents }: { documents: DocumentItem[] }) {
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [current, setCurrent] = useState<ConversationDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [question, setQuestion] = useState('')
  const [sending, setSending] = useState(false)
  const [stage, setStage] = useState<'search' | 'generation'>('search')
  const [selectedIds, setSelectedIds] = useState<string[]>([])
  const [showDocuments, setShowDocuments] = useState(false)
  const [showSidebar, setShowSidebar] = useState(false)
  const [renaming, setRenaming] = useState(false)
  const [title, setTitle] = useState('')
  const [deleting, setDeleting] = useState(false)
  const [error, setError] = useState('')
  const endRef = useRef<HTMLDivElement>(null)
  const readyDocuments = documents.filter((document) => document.active && document.status === 'ready')

  const loadConversations = async () => {
    try {
      const items = await api.conversations()
      setConversations(items)
      if (!current && items.length) {
        const detail = await api.conversation(items[0].id)
        setCurrent(detail)
        setSelectedIds(detail.document_ids)
      }
    } catch {
      setError('Не удалось загрузить диалоги')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { void loadConversations() }, [])

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [current?.messages.length, sending])

  const openConversation = async (id: string) => {
    setError('')
    try {
      const detail = await api.conversation(id)
      setCurrent(detail)
      setSelectedIds(detail.document_ids)
      setShowSidebar(false)
    } catch {
      setError('Не удалось открыть диалог')
    }
  }

  const create = async () => {
    const conversation = await api.createConversation()
    setConversations((items) => [conversation, ...items])
    setCurrent({ ...conversation, messages: [] })
    setSelectedIds([])
    setShowSidebar(false)
  }

  const updateSelection = async (ids: string[]) => {
    setSelectedIds(ids)
    if (!current) return
    setCurrent({ ...current, document_ids: ids })
    try {
      const updated = await api.updateConversation(current.id, { document_ids: ids })
      setConversations((items) => items.map((item) => item.id === updated.id ? updated : item))
    } catch {
      setError('Не удалось сохранить выбор документов')
    }
  }

  const send = async () => {
    const value = question.trim()
    if (!value || sending) return
    setSending(true)
    setStage('search')
    setError('')
    setQuestion('')
    let activeId = current?.id
    try {
      let id = activeId
      if (!id) {
        const created = await api.createConversation(selectedIds)
        id = created.id
        activeId = created.id
        setCurrent({ ...created, messages: [] })
      }
      const temporaryUser: Message = { id: `temp-${Date.now()}`, conversation_id: id, role: 'user', content: value, sources: [], status: 'done', error: null, standalone_question: null, created_at: new Date().toISOString() }
      setCurrent((previous) => previous ? { ...previous, messages: [...previous.messages, temporaryUser] } : previous)
      await ask(id, value, selectedIds, setStage)
      const [detail, list] = await Promise.all([api.conversation(id), api.conversations()])
      setCurrent(detail)
      setConversations(list)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Не удалось задать вопрос')
      setQuestion(value)
      if (activeId) {
        try { setCurrent(await api.conversation(activeId)) } catch { /* сохраняем локальную историю */ }
      }
    } finally {
      setSending(false)
    }
  }


  const rename = async (event: FormEvent) => {
    event.preventDefault()
    if (!current || !title.trim()) return
    const updated = await api.updateConversation(current.id, { title: title.trim() })
    setCurrent({ ...current, title: updated.title })
    setConversations((items) => items.map((item) => item.id === updated.id ? updated : item))
    setRenaming(false)
  }

  const remove = async () => {
    if (!current) return
    await api.deleteConversation(current.id)
    const items = conversations.filter((item) => item.id !== current.id)
    setConversations(items)
    setCurrent(null)
    setDeleting(false)
    if (items.length) await openConversation(items[0].id)
  }

  const keyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      void send()
    }
  }

  if (loading) return <div className="page-loading"><Spinner /></div>

  return <div className="chat-layout">
    <aside className={`conversations-sidebar ${showSidebar ? 'mobile-open' : ''}`}>
      <div className="conversations-heading"><h2>Диалоги</h2><button className="icon-button mobile-close" onClick={() => setShowSidebar(false)} aria-label="Закрыть список"><Icon name="close" /></button></div>
      <button className="button primary new-chat" onClick={() => void create()}><Icon name="plus" size={18} /> Новый диалог</button>
      <div className="conversation-list">{conversations.length === 0 ? <p className="empty-sidebar">Здесь появится история ваших вопросов.</p> : conversations.map((conversation) => <button key={conversation.id} className={current?.id === conversation.id ? 'active' : ''} onClick={() => void openConversation(conversation.id)}><Icon name="chat" size={17} /><span><strong>{conversation.title}</strong><small>{formatDate(conversation.updated_at)}</small></span></button>)}</div>
    </aside>
    {showSidebar && <button className="sidebar-overlay" aria-label="Закрыть список диалогов" onClick={() => setShowSidebar(false)} />}
    <section className="chat-main">
      <header className="chat-header">
        <div className="chat-title"><button className="icon-button conversations-toggle" onClick={() => setShowSidebar(true)} aria-label="Открыть диалоги"><Icon name="chat" /></button><div><h1>{current?.title || 'Новый диалог'}</h1><span>{readyDocuments.length} готовых документов в библиотеке</span></div></div>
        {current && <div className="chat-actions"><button className="icon-button" title="Переименовать" onClick={() => { setTitle(current.title); setRenaming(true) }}><Icon name="edit" size={18} /></button><button className="icon-button danger" title="Удалить диалог" onClick={() => setDeleting(true)}><Icon name="trash" size={18} /></button></div>}
      </header>
      <div className="document-scope">
        <button className={`scope-button ${selectedIds.length ? 'filtered' : ''}`} onClick={() => setShowDocuments(!showDocuments)}><Icon name="docs" size={17} /><span>{selectedIds.length ? `Выбрано документов: ${selectedIds.length}` : 'Поиск по всем документам'}</span><Icon name="chevron" size={15} /></button>
        {showDocuments && <div className="scope-popover"><div className="scope-popover-header"><strong>Область поиска</strong><button className="text-button" onClick={() => void updateSelection([])}>Сбросить</button></div>{readyDocuments.length === 0 ? <p>Сначала загрузите и дождитесь обработки документа.</p> : readyDocuments.map((document) => <label key={document.id}><input type="checkbox" checked={selectedIds.includes(document.id)} onChange={() => void updateSelection(selectedIds.includes(document.id) ? selectedIds.filter((id) => id !== document.id) : [...selectedIds, document.id])} /><span>{document.name}<small>Версия {document.version}</small></span></label>)}</div>}
      </div>
      {error && <div className="inline-alert error"><Icon name="alert" />{error}<button className="icon-button" onClick={() => setError('')}><Icon name="close" size={16} /></button></div>}
      <div className="messages-area">
        {!current || current.messages.length === 0 ? <div className="chat-empty"><span className="empty-icon"><Icon name="chat" size={29} /></span><h2>Что хотите узнать?</h2><p>Задайте вопрос по загруженным документам. Ответ будет содержать ссылки на проверяемые источники.</p>{readyDocuments.length === 0 && <a className="button secondary" href="#documents">Загрузить первый документ</a>}<div className="question-hints"><button onClick={() => setQuestion('Каковы основные условия возврата?')}>Каковы основные условия возврата?</button><button onClick={() => setQuestion('Есть ли противоречия в документах?')}>Есть ли противоречия в документах?</button></div></div> : <div className="messages-list">
          {current.messages.map((message) => message.role === 'user' ? <div className="message user-message" key={message.id}><div className="user-bubble">{message.content}</div></div> : <AssistantMessage key={message.id} message={message} />)}
          {sending && <div className="message assistant-message"><div className="message-avatar"><Icon name="book" size={18} /></div><div className="thinking"><Spinner small /><span>{stage === 'search' ? 'Ищем релевантные фрагменты…' : 'Формируем ответ по источникам…'}</span></div></div>}
          <div ref={endRef} />
        </div>}
      </div>
      <div className="composer-wrap"><div className={`composer ${sending ? 'disabled' : ''}`}><textarea value={question} onChange={(event) => setQuestion(event.target.value)} onKeyDown={keyDown} placeholder="Задайте вопрос по документам…" rows={1} disabled={sending} aria-label="Вопрос" /><button className="send-button" onClick={() => void send()} disabled={!question.trim() || sending} aria-label="Отправить"><Icon name="send" size={19} /></button></div><p>Enter — отправить · Shift + Enter — новая строка. Проверяйте важные сведения по источникам.</p></div>
    </section>

    {renaming && <Modal title="Переименовать диалог" onClose={() => setRenaming(false)}><form onSubmit={(event) => void rename(event)}><label className="field"><span>Название</span><input autoFocus value={title} onChange={(event) => setTitle(event.target.value)} maxLength={200} /></label><div className="modal-actions"><button className="button primary" type="submit">Сохранить</button><button className="button secondary" type="button" onClick={() => setRenaming(false)}>Отмена</button></div></form></Modal>}
    {deleting && <Modal title="Удалить диалог?" onClose={() => setDeleting(false)}><p className="modal-description">История сообщений и оценки ответов будут удалены. Документы останутся в библиотеке.</p><div className="modal-actions"><button className="button danger-button" onClick={() => void remove()}>Удалить</button><button className="button secondary" onClick={() => setDeleting(false)}>Отмена</button></div></Modal>}
  </div>
}
