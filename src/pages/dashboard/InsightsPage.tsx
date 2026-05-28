import { FormEvent, useEffect, useRef, useState } from 'react'
import { ArrowUp, Bot, ChevronUp, Sparkles, User2 } from 'lucide-react'
import QueryResultChart from '@/components/charts/QueryResultChart'

type MessageRole = 'assistant' | 'user'

interface ChartIntent {
  sql: string
  title: string
  description: string
}

interface QueryResponse {
  query: string
  event_name: string
  intent: ChartIntent
  image: string
}

interface ChatMessage {
  id: number
  role: MessageRole
  content: string
  result?: QueryResponse
  duration?: number
}

const EVENT_NAME = 'sudan_2023'

const starterPrompts = [
  { label: 'line',         prompt: 'How has the number of events changed week by week?' },
  { label: 'multi-line',   prompt: 'How does media attention compare to event count over time?' },
  { label: 'bar',          prompt: 'Which actors have been most active overall?' },
  { label: 'grouped-bar',  prompt: 'Which event types dominate in Khartoum compared to Darfur?' },
  { label: 'stacked-area', prompt: 'What share of events each month were violent?' },
  { label: 'scatter',      prompt: 'Which actors are both highly active and highly hostile?' },
  { label: 'table',        prompt: 'Show me the most recent events.' },
]

async function submitQuery(
  promptText: string,
  onProgress: (stage: string, message: string, progress?: number) => void,
): Promise<QueryResponse> {
  const controller = new AbortController()
  const timeout = setTimeout(() => controller.abort(), 900000) // 15 min — SD on CPU is slow

  try {
    const response = await fetch('/query', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query: promptText, event_name: EVENT_NAME }),
      signal: controller.signal,
    })

    if (!response.ok) {
      let detail = `${response.status} ${response.statusText}`
      try {
        const errorBody = (await response.json()) as { detail?: string }
        detail = errorBody.detail || detail
      } catch {
        const text = await response.text()
        if (text) detail = text
      }
      throw new Error(detail)
    }

    const reader = response.body!.getReader()
    const decoder = new TextDecoder()
    let buffer = ''

    while (true) {
      const { done, value } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() ?? ''

      for (const line of lines) {
        if (!line.startsWith('data: ')) continue
        const event = JSON.parse(line.slice(6)) as {
          stage: string
          message?: string
          progress?: number
          result?: QueryResponse
        }

        if (event.stage === 'error') throw new Error(event.message ?? 'Unknown error')
        if (event.stage === 'done') return event.result!
        onProgress(event.stage, event.message ?? '', event.progress)
      }
    }

    throw new Error('Stream ended without a result.')
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw new Error('Request timed out. The model is taking too long — try again.')
    }
    throw err
  } finally {
    clearTimeout(timeout)
  }
}

function MessageBubble({ message }: { message: ChatMessage }) {
  const isAssistant = message.role === 'assistant'
  const hasChart = isAssistant && Boolean(message.result)

  return (
    <div className={`flex gap-4 ${isAssistant ? 'justify-start' : 'justify-end'}`}>
      {isAssistant && (
        <div className="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-2xl bg-brand-600 text-white shadow-sm">
          <Bot className="h-5 w-5" />
        </div>
      )}

      <div
        className={`rounded-[28px] px-5 py-4 text-sm leading-7 shadow-sm ${
          isAssistant ? 'bg-white text-gray-700 ring-1 ring-gray-200' : 'bg-gray-900 text-white'
        } ${hasChart ? 'w-full max-w-5xl' : 'max-w-3xl'}`}
      >
        <p className="mb-2 text-xs font-semibold uppercase tracking-[0.18em] text-gray-400">
          {isAssistant ? 'Anchor AI' : 'You'}
        </p>
        {message.content && <div className="whitespace-pre-wrap">{message.content}</div>}

        {isAssistant && message.result && (
          <>
            <QueryResultChart
              image={message.result.image}
              title={message.result.intent.title}
            />

            <div className="mt-3 space-y-2 border-t border-gray-100 pt-3 text-xs text-gray-400">
              <div className="rounded-md bg-gray-100 px-3 py-2 font-mono text-gray-600 break-all">
                {message.result.intent.sql}
              </div>
              <div className="rounded-md bg-gray-50 px-3 py-2 text-gray-500 italic leading-relaxed">
                <span className="font-medium not-italic text-gray-400">SD prompt: </span>
                {message.result.intent.description}
              </div>
              <div className="flex flex-wrap gap-x-6 gap-y-1">
                {message.duration !== undefined && (
                  <span>
                    <span className="font-medium text-gray-500">Response time:</span> {message.duration.toFixed(2)}s
                  </span>
                )}
              </div>
            </div>
          </>
        )}
      </div>

      {!isAssistant && (
        <div className="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-2xl bg-gray-200 text-gray-700 shadow-sm">
          <User2 className="h-5 w-5" />
        </div>
      )}
    </div>
  )
}

function LoadingBubble({ message, stage, progress }: { message?: string; stage?: string; progress?: number }) {
  return (
    <div className="flex gap-4">
      <div className="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-2xl bg-brand-600 text-white shadow-sm">
        <Bot className="h-5 w-5" />
      </div>
      <div className="min-w-64 rounded-[28px] bg-white px-5 py-4 shadow-sm ring-1 ring-gray-200">
        <p className="mb-2 text-xs font-semibold uppercase tracking-[0.18em] text-gray-400">
          Anchor AI
        </p>
        {message ? (
          <div>
            <div className="flex items-center gap-2 text-sm text-gray-600">
              <span>{message}</span>
              <span className="flex gap-1">
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-brand-300" />
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-brand-400 [animation-delay:120ms]" />
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-brand-500 [animation-delay:240ms]" />
              </span>
            </div>
            {stage === 'image' && progress !== undefined && (
              <div className="mt-3 w-64">
                <div className="h-2 w-full overflow-hidden rounded-full bg-gray-100">
                  <div
                    className="h-2 rounded-full bg-brand-500 transition-all duration-300"
                    style={{ width: `${progress}%` }}
                  />
                </div>
                <p className="mt-1 text-xs text-gray-400">{progress}% complete</p>
              </div>
            )}
          </div>
        ) : (
          <div className="flex items-center gap-2">
            <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-brand-300" />
            <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-brand-400 [animation-delay:120ms]" />
            <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-brand-500 [animation-delay:240ms]" />
          </div>
        )}
      </div>
    </div>
  )
}

export default function InsightsPage() {
  const [input, setInput] = useState('')
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [isThinking, setIsThinking] = useState(false)
  const [loadingStage, setLoadingStage] = useState<string>('')
  const [loadingMessage, setLoadingMessage] = useState<string>('')
  const [imageProgress, setImageProgress] = useState<number>(0)
  const [dropupOpen, setDropupOpen] = useState(false)
  const nextIdRef = useRef(1)
  const scrollRef = useRef<HTMLDivElement | null>(null)
  const inputRef = useRef<HTMLTextAreaElement | null>(null)

  useEffect(() => {
    if (!scrollRef.current) return
    scrollRef.current.scrollTop = scrollRef.current.scrollHeight
  }, [messages, isThinking])

  const submitPrompt = async (promptText: string) => {
    const trimmed = promptText.trim()
    if (!trimmed || isThinking) return

    const userMessage: ChatMessage = {
      id: nextIdRef.current++,
      role: 'user',
      content: trimmed,
    }

    setMessages((current) => [...current, userMessage])
    setInput('')
    setIsThinking(true)
    setLoadingStage('')
    setLoadingMessage('')
    setImageProgress(0)

    try {
      const start = performance.now()
      const result = await submitQuery(trimmed, (stage, message, progress) => {
        setLoadingStage(stage)
        setLoadingMessage(message)
        if (stage === 'image' && progress !== undefined) setImageProgress(progress)
      })
      const duration = (performance.now() - start) / 1000
      const assistantMessage: ChatMessage = {
        id: nextIdRef.current++,
        role: 'assistant',
        content: '',
        result,
        duration,
      }
      setMessages((current) => [...current, assistantMessage])
    } catch (error) {
      const assistantMessage: ChatMessage = {
        id: nextIdRef.current++,
        role: 'assistant',
        content:
          error instanceof Error
            ? `I could not generate a chart from the local model yet.\n\n${error.message}`
            : 'I could not generate a chart from the local model yet.',
      }
      setMessages((current) => [...current, assistantMessage])
    } finally {
      setIsThinking(false)
    }
  }

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    void submitPrompt(input)
  }

  const handleDropupSelect = (promptText: string) => {
    setInput(promptText)
    setDropupOpen(false)
    inputRef.current?.focus()
  }

  return (
    <div className="flex h-[calc(100vh-7.5rem)] min-h-[680px] flex-col overflow-hidden rounded-[32px] bg-[radial-gradient(circle_at_top,#eef4ff_0%,#f8fafc_42%,#eef2f7_100%)] shadow-[0_28px_80px_rgba(15,23,42,0.08)] ring-1 ring-white/70">
      <div className="border-b border-white/70 bg-white/65 px-8 py-5 backdrop-blur-xl">
        <div className="flex items-center justify-between gap-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.24em] text-brand-600">
              Anchor Analyst Workspace
            </p>
          </div>

          <div className="flex items-center gap-2 rounded-full bg-white px-4 py-2 text-sm font-medium text-gray-600 shadow-sm ring-1 ring-gray-200">
            <Sparkles className="h-4 w-4 text-brand-500" />
            Local model chart generation
          </div>
        </div>
      </div>

      <div ref={scrollRef} className="flex-1 overflow-y-auto px-6 py-6 sm:px-8">
        {messages.length === 0 ? (
          <div className="mx-auto flex h-full max-w-4xl flex-col items-center justify-center text-center">
            <div className="flex h-20 w-20 items-center justify-center rounded-[28px] bg-brand-600 text-white shadow-[0_20px_45px_rgba(92,124,250,0.28)]">
              <Bot className="h-10 w-10" />
            </div>

            <h2 className="mt-8 text-4xl font-semibold tracking-tight text-gray-900">
              Ask Anchor AI for a chart
            </h2>
            <p className="mt-4 max-w-2xl text-base leading-8 text-gray-500">
              Choose a common question or ask about conflict activity, actors, locations, event types, tone, or media attention.
            </p>

            <div className="mt-10 grid w-full gap-3 text-left sm:grid-cols-2">
              {starterPrompts.map(({ label, prompt }) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => void submitPrompt(prompt)}
                  className="rounded-[24px] bg-white/90 px-5 py-4 text-left shadow-sm ring-1 ring-gray-200 transition hover:-translate-y-0.5 hover:bg-white hover:shadow-md"
                >
                  <span className="mb-1 block text-[10px] font-semibold uppercase tracking-widest text-brand-500">{label}</span>
                  <span className="text-sm font-medium text-gray-700">{prompt}</span>
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="mx-auto max-w-6xl space-y-6">
            {messages.map((message) => (
              <MessageBubble key={message.id} message={message} />
            ))}
            {isThinking && <LoadingBubble stage={loadingStage} message={loadingMessage} progress={imageProgress} />}
          </div>
        )}
      </div>

      <div className="border-t border-white/70 bg-white/80 px-6 py-5 backdrop-blur-xl sm:px-8">
        <div className="mx-auto max-w-4xl">
          <form
            onSubmit={handleSubmit}
            className="relative rounded-[30px] bg-white p-3 shadow-[0_18px_35px_rgba(15,23,42,0.07)] ring-1 ring-gray-200"
          >
            {messages.length > 0 && dropupOpen && (
              <div className="absolute bottom-full left-0 mb-2 w-full rounded-[20px] bg-white shadow-[0_8px_30px_rgba(15,23,42,0.12)] ring-1 ring-gray-200 overflow-hidden">
                {starterPrompts.map(({ label, prompt }) => (
                  <button
                    key={prompt}
                    type="button"
                    onClick={() => handleDropupSelect(prompt)}
                    className="w-full px-5 py-3 text-left text-sm text-gray-700 transition hover:bg-gray-50"
                  >
                    <span className="mr-2 text-[10px] font-semibold uppercase tracking-widest text-brand-500">{label}</span>
                    {prompt}
                  </button>
                ))}
              </div>
            )}

            <div className="flex items-end gap-3">
              <textarea
                ref={inputRef}
                value={input}
                onChange={(event) => setInput(event.target.value)}
                rows={1}
                placeholder="Ask for a chart..."
                className="max-h-40 min-h-[52px] flex-1 resize-none border-0 bg-transparent px-3 py-3 text-sm text-gray-700 placeholder:text-gray-400 focus:outline-none focus:ring-0"
              />

              {messages.length > 0 && (
                <button
                  type="button"
                  disabled={isThinking}
                  onClick={() => setDropupOpen((o) => !o)}
                  className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gray-100 text-gray-600 transition hover:bg-gray-200 disabled:cursor-not-allowed disabled:opacity-50"
                  aria-label="Show suggested questions"
                >
                  <ChevronUp className={`h-5 w-5 transition-transform ${dropupOpen ? 'rotate-180' : ''}`} />
                </button>
              )}

              <button
                type="submit"
                disabled={!input.trim() || isThinking}
                className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gray-900 text-white transition hover:bg-black disabled:cursor-not-allowed disabled:bg-gray-300"
                aria-label="Send query"
              >
                <ArrowUp className="h-5 w-5" />
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  )
}
