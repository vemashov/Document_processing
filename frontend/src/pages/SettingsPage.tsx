import { useEffect, useState } from 'react'
import type { ChangeEvent, FormEvent } from 'react'
import { api } from '../api'
import type { Diagnostic, Settings } from '../types'
import { formatDate, Icon, Modal, Spinner } from '../components/ui'

type TestState = { loading: boolean; ok?: boolean; message?: string }

export default function SettingsPage() {
  const [settings, setSettings] = useState<Settings | null>(null)
  const [diagnostics, setDiagnostics] = useState<Diagnostic[]>([])
  const [saving, setSaving] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [resetting, setResetting] = useState(false)
  const [tests, setTests] = useState<Record<'llm' | 'embedding', TestState>>({ llm: { loading: false }, embedding: { loading: false } })

  const loadDiagnostics = async () => {
    try { setDiagnostics(await api.diagnostics()) } catch { setError('Не удалось загрузить диагностику') }
  }

  useEffect(() => {
    Promise.all([api.settings(), api.diagnostics()]).then(([loaded, logs]) => {
      setSettings(loaded)
      setDiagnostics(logs)
    }).catch(() => setError('Не удалось загрузить настройки'))
  }, [])

  if (!settings) return <div className="page-loading">{error ? <div className="inline-alert error">{error}</div> : <Spinner />}</div>

  const update = (key: keyof Settings, value: string | number | boolean) => {
    setSettings({ ...settings, [key]: value })
    setNotice('')
  }
  const number = (key: keyof Settings) => (event: ChangeEvent<HTMLInputElement>) => update(key, Number(event.target.value))

  const save = async (event?: FormEvent) => {
    event?.preventDefault()
    setSaving(true)
    setNotice('')
    setError('')
    try {
      const saved = await api.saveSettings(settings)
      setSettings(saved)
      setNotice('Настройки сохранены')
    } catch {
      setError('Проверьте значения полей и повторите сохранение')
    } finally {
      setSaving(false)
    }
  }

  const reset = async () => {
    const defaults = await api.resetSettings()
    setSettings(defaults)
    setResetting(false)
    setNotice('Восстановлены безопасные значения по умолчанию')
    setError('')
  }

  const test = async (kind: 'llm' | 'embedding') => {
    setTests({ ...tests, [kind]: { loading: true } })
    try {
      await save()
      const result = await api.testConnection(kind)
      setTests((previous) => ({ ...previous, [kind]: { loading: false, ...result } }))
    } catch {
      setTests((previous) => ({ ...previous, [kind]: { loading: false, ok: false, message: 'Сначала исправьте и сохраните настройки' } }))
    }
  }

  return <div className="page settings-page">
    <header className="page-header"><div><span className="eyebrow">Конфигурация</span><h1>Настройки</h1><p>Модели, индексация и параметры поиска для этого рабочего пространства.</p></div><button className="button primary desktop-action" onClick={() => void save()} disabled={saving}>{saving ? <Spinner small /> : <Icon name="check" />} Сохранить</button></header>
    {notice && <div className="inline-alert success"><Icon name="check" />{notice}</div>}
    {error && <div className="inline-alert error"><Icon name="alert" />{error}</div>}
    <form onSubmit={(event) => void save(event)}>
      <section className="settings-section"><div className="settings-section-title"><span><Icon name="chat" /></span><div><h2>Языковая модель</h2><p>Формирует ответы только на основе найденного контекста.</p></div></div><div className="settings-grid">
        <label className="field"><span>Провайдер</span><select value={settings.llm_provider} onChange={(event) => update('llm_provider', event.target.value)}><option value="zai">Z.AI (GLM)</option><option value="kimi">Kimi (Moonshot AI)</option><option value="openai">Другой OpenAI-compatible API</option></select></label>
        <label className="field"><span>Название модели</span><input value={settings.llm_model} onChange={(event) => update('llm_model', event.target.value)} required /></label>
        <label className="field field-wide"><span>Base URL</span><input type="url" value={settings.llm_base_url} onChange={(event) => update('llm_base_url', event.target.value)} required /><small>{settings.llm_provider === 'zai' ? 'Z.AI Coding Plan: https://api.z.ai/api/coding/paas/v4' : settings.llm_provider === 'kimi' ? 'Kimi Platform: https://api.moonshot.ai/v1' : 'Например, https://api.openai.com/v1'}</small></label>
        {settings.llm_provider !== 'kimi' && <label className="field"><span>Temperature</span><input type="number" min={0} max={2} step={0.1} value={settings.temperature} onChange={number('temperature')} /><small>Для ответов по документам лучше ниже: 0–0.3</small></label>}
        {settings.llm_provider !== 'openai' && <label className="field"><span>Reasoning effort</span><select value={settings.reasoning_effort} onChange={(event) => update('reasoning_effort', event.target.value)}><option value="low">Low</option><option value="high">High</option><option value="max">Max</option></select><small>Для GLM применяется с 5.2 при включённом thinking</small></label>}
        {settings.llm_provider === 'zai' && <label className="checkbox-field"><input type="checkbox" checked={settings.thinking_enabled} onChange={(event) => update('thinking_enabled', event.target.checked)} /><span><strong>Включить thinking</strong><small>В GLM 5.3/5.4 thinking принудительный и не отключается</small></span></label>}
      </div><div className="connection-row"><button className="button secondary small" type="button" onClick={() => void test('llm')} disabled={tests.llm.loading}>{tests.llm.loading ? <Spinner small /> : <Icon name="refresh" size={16} />} Проверить соединение</button><span className="secret-state"><Icon name="check" size={15} /> API-ключ {settings.secrets.llm ? 'задан в серверном окружении' : 'не задан в серверном окружении'}</span>{tests.llm.message && <span className={tests.llm.ok ? 'test-success' : 'text-error'}>{tests.llm.message}</span>}</div></section>

      <section className="settings-section"><div className="settings-section-title"><span><Icon name="search" /></span><div><h2>Embedding-модель</h2><p>Преобразует фрагменты и вопросы в векторы для поиска.</p></div></div><div className="settings-grid">
        <label className="field"><span>Провайдер</span><select value={settings.embedding_provider} onChange={(event) => update('embedding_provider', event.target.value)}><option value="local">Локальная модель (SentenceTransformers)</option><option value="openai">OpenAI-compatible API</option></select></label>
        <label className="field"><span>Название модели</span><input value={settings.embedding_model} onChange={(event) => update('embedding_model', event.target.value)} required /></label>
        {settings.embedding_provider !== 'local' && <label className="field field-wide"><span>Base URL</span><input type="url" value={settings.embedding_base_url} onChange={(event) => update('embedding_base_url', event.target.value)} required /></label>}
      </div><div className="connection-row"><button className="button secondary small" type="button" onClick={() => void test('embedding')} disabled={tests.embedding.loading}>{tests.embedding.loading ? <Spinner small /> : <Icon name="refresh" size={16} />} Проверить соединение</button>{settings.embedding_provider === 'openai' && <span className="secret-state">API-ключ {settings.secrets.embedding ? 'задан в серверном окружении' : 'не задан в серверном окружении'}</span>}{tests.embedding.message && <span className={tests.embedding.ok ? 'test-success' : 'text-error'}>{tests.embedding.message}</span>}</div><p className="settings-note"><Icon name="info" size={16} /> {settings.embedding_provider === 'local' ? 'Модель скачается при первой индексации и затем будет работать локально на CPU. API-ключ не нужен. ' : ''}После смены embedding-модели переиндексируйте документы на экране «Документы». Старый индекс не смешивается с новым.</p></section>

      <section className="settings-section"><div className="settings-section-title"><span><Icon name="docs" /></span><div><h2>Индексация и поиск</h2><p>Изменения chunking применяются при следующей обработке документа.</p></div></div><div className="settings-grid numeric-grid">
        <label className="field"><span>Размер фрагмента, символов</span><input type="number" min={200} max={8000} value={settings.chunk_size} onChange={number('chunk_size')} /></label>
        <label className="field"><span>Перекрытие, символов</span><input type="number" min={0} max={2000} value={settings.chunk_overlap} onChange={number('chunk_overlap')} /></label>
        <label className="field"><span>Количество фрагментов</span><input type="number" min={1} max={20} value={settings.retrieval_top_k} onChange={number('retrieval_top_k')} /></label>
        <label className="field"><span>Порог релевантности</span><input type="number" min={-1} max={1} step={0.05} value={settings.similarity_threshold} onChange={number('similarity_threshold')} /><small>Выше порог — строже поиск</small></label>
        <label className="field"><span>Лимит контекста, символов</span><input type="number" min={1000} max={60000} value={settings.max_context_chars} onChange={number('max_context_chars')} /></label>
        <label className="field"><span>Лимит ответа, токенов</span><input type="number" min={100} max={4000} value={settings.max_answer_tokens} onChange={number('max_answer_tokens')} /></label>
        <label className="field"><span>Сообщений в истории</span><input type="number" min={0} max={20} value={settings.history_messages} onChange={number('history_messages')} /></label>
        <label className="field"><span>Таймаут провайдера, секунд</span><input type="number" min={10} max={600} value={settings.request_timeout_seconds} onChange={number('request_timeout_seconds')} /></label>
      </div></section>
      <div className="settings-bottom"><button className="button primary" type="submit" disabled={saving}>{saving ? <Spinner small /> : <Icon name="check" />} Сохранить настройки</button><button className="button ghost" type="button" onClick={() => setResetting(true)}>Сбросить к значениям по умолчанию</button></div>
    </form>

    <section className="diagnostics-section"><div className="section-heading"><div><h2>Диагностика запросов</h2><p>Последние 100 технических событий. Секреты в журнал не записываются.</p></div><button className="icon-button" title="Обновить" onClick={() => void loadDiagnostics()}><Icon name="refresh" size={18} /></button></div>{diagnostics.length === 0 ? <div className="empty-diagnostics">Записи появятся после первого вопроса в чате.</div> : <div className="diagnostics-table-wrap"><table className="diagnostics-table"><thead><tr><th>Время</th><th>Статус</th><th>Поиск</th><th>Генерация</th><th>Фрагменты</th><th>Токены</th><th>Модель</th></tr></thead><tbody>{diagnostics.map((log) => <tr key={log.id}><td>{formatDate(log.started_at)}{log.error && <span className="log-error" title={log.error}>{log.error}</span>}</td><td><span className={`log-status ${log.status}`}>{log.status}</span></td><td>{log.retrieval_ms.toFixed(0)} мс</td><td>{log.generation_ms.toFixed(0)} мс</td><td>{log.used_chunks} / {log.found_chunks}</td><td>{log.prompt_tokens ?? '—'} / {log.completion_tokens ?? '—'}</td><td>{log.llm_model}</td></tr>)}</tbody></table></div>}</section>

    {resetting && <Modal title="Сбросить настройки?" onClose={() => setResetting(false)}><p className="modal-description">Провайдеры, модели и параметры RAG вернутся к безопасным значениям по умолчанию. Документы и история диалогов не изменятся. API-ключи останутся только в серверном окружении.</p><div className="modal-actions"><button className="button danger-button" onClick={() => void reset()}>Сбросить</button><button className="button secondary" onClick={() => setResetting(false)}>Отмена</button></div></Modal>}
  </div>
}
