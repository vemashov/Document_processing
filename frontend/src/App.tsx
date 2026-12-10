import { useCallback, useEffect, useState } from 'react'
import { api } from './api'
import type { DocumentItem } from './types'
import DocumentsPage from './pages/DocumentsPage'
import ChatPage from './pages/ChatPage'
import SettingsPage from './pages/SettingsPage'
import DiagnosticsPage from './pages/DiagnosticsPage'
import EvaluationPage from './pages/EvaluationPage'
import { Icon } from './components/ui'

type Page = 'documents' | 'chat' | 'diagnostics' | 'evaluation' | 'settings'

const pageFromHash = (): Page => {
  const page = window.location.hash.slice(1)
  return page === 'chat' || page === 'settings' || page === 'diagnostics' || page === 'evaluation' ? page : 'documents'
}

export default function App() {
  const [page, setPage] = useState<Page>(pageFromHash)
  const [documents, setDocuments] = useState<DocumentItem[]>([])
  const [loading, setLoading] = useState(true)
  const [serverError, setServerError] = useState(false)

  const refreshDocuments = useCallback(async () => {
    try {
      setDocuments(await api.documents())
      setServerError(false)
    } catch {
      setServerError(true)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const onHash = () => setPage(pageFromHash())
    window.addEventListener('hashchange', onHash)
    void refreshDocuments()
    return () => window.removeEventListener('hashchange', onHash)
  }, [refreshDocuments])

  useEffect(() => {
    if (!documents.some((item) => item.status === 'processing' || item.status === 'uploaded')) return
    const timer = window.setInterval(() => void refreshDocuments(), 1800)
    return () => window.clearInterval(timer)
  }, [documents, refreshDocuments])

  const navigate = (next: Page) => {
    window.location.hash = next
    setPage(next)
  }

  return <div className="app-shell">
    <aside className="sidebar">
      <button className="brand" onClick={() => navigate('documents')} aria-label="Knowledge Assistant — документы">
        <span className="brand-mark"><Icon name="book" size={23} /></span>
        <span><strong>Knowledge</strong><small>Assistant</small></span>
      </button>
      <nav className="main-nav" aria-label="Основная навигация">
        <button className={page === 'documents' ? 'active' : ''} onClick={() => navigate('documents')}><Icon name="docs" /><span>Документы</span></button>
        <button className={page === 'chat' ? 'active' : ''} onClick={() => navigate('chat')}><Icon name="chat" /><span>Чат</span></button>
        <button className={page === 'diagnostics' ? 'active' : ''} onClick={() => navigate('diagnostics')}><Icon name="search" /><span>Диагностика</span></button>
        <button className={page === 'evaluation' ? 'active' : ''} onClick={() => navigate('evaluation')}><Icon name="check" /><span>Оценка</span></button>
        <button className={page === 'settings' ? 'active' : ''} onClick={() => navigate('settings')}><Icon name="settings" /><span>Настройки</span></button>
      </nav>
      <div className="sidebar-footer"><span className={`connection-dot ${serverError ? 'offline' : ''}`} /><span>{serverError ? 'Сервер недоступен' : 'Локальное рабочее пространство'}</span></div>
    </aside>
    <main className="main-content">
      {serverError && <div className="global-error"><Icon name="alert" /> Нет соединения с backend. Проверьте, запущен ли сервер на порту 8000.</div>}
      {loading ? <div className="page-loading"><span className="spinner" /></div> : <>
        {page === 'documents' && <DocumentsPage documents={documents} refresh={refreshDocuments} />}
        {page === 'chat' && <ChatPage documents={documents} />}
        {page === 'diagnostics' && <DiagnosticsPage documents={documents} />}
        {page === 'evaluation' && <EvaluationPage documents={documents} />}
        {page === 'settings' && <SettingsPage />}
      </>}
    </main>
  </div>
}
