import { useState, useRef, useEffect, useCallback } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { useQueryClient } from '@tanstack/react-query';
import { useAgentSessions, useSessionMessages, useDeleteSession } from '../api/hooks';

interface TextBlock {
  type: 'text';
  text: string;
}

interface ThinkingBlock {
  type: 'thinking';
  thinking: string;
}

interface ToolUseBlock {
  type: 'tool_use';
  id: string;
  name: string;
  input: string;
}

interface ToolResultBlock {
  type: 'tool_result';
  tool_use_id: string;
  content: string;
  is_error: boolean;
}

type Block = TextBlock | ThinkingBlock | ToolUseBlock | ToolResultBlock;

interface AssistantMsg {
  type: 'assistant';
  blocks: Block[];
}

interface ResultMsg {
  type: 'result';
  result: string;
  duration_ms: number;
  total_cost_usd: number;
  num_turns: number;
  session_id: string;
}

interface ErrorMsg {
  type: 'error';
  message: string;
}

interface SystemMsg {
  type: 'system';
  subtype: string;
  session_id?: string;
}

interface UserMsg {
  type: 'user';
  text: string;
}

type ChatMessage = AssistantMsg | ResultMsg | ErrorMsg | SystemMsg | UserMsg;

const MODELS = [
  { id: 'claude-opus-4-6', label: 'Opus 4.6', cost: '$5/$25' },
  { id: 'claude-sonnet-4-6', label: 'Sonnet 4.6', cost: '$3/$15' },
  { id: 'claude-haiku-4-5-20251001', label: 'Haiku 4.5', cost: '$1/$5' },
];

const SESSION_STORAGE_KEY = 'cortex-agent-active-session';

function formatSessionDate(iso: string): string {
  const d = new Date(iso);
  const now = new Date();
  const diffMs = now.getTime() - d.getTime();
  const diffDays = Math.floor(diffMs / 86400000);
  if (diffDays === 0) return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  if (diffDays === 1) return 'Yesterday';
  if (diffDays < 7) return d.toLocaleDateString([], { weekday: 'short' });
  return d.toLocaleDateString([], { month: 'short', day: 'numeric' });
}

const TOOL_ICONS: Record<string, string> = {
  Read: '\u25B7',
  Glob: '\u25CB',
  Grep: '\u2315',
  Bash: '\u25B6',
  WebSearch: '\u26B2',
  WebFetch: '\u21E9',
  Edit: '\u270E',
  Write: '\u2710',
};

function ToolActivity({ block }: { block: ToolUseBlock }) {
  const [expanded, setExpanded] = useState(false);
  const icon = TOOL_ICONS[block.name] || '\u2022';

  return (
    <div
      className="flex items-start gap-2 px-3 py-1.5 rounded text-xs cursor-pointer hover:bg-white/5 transition-colors"
      onClick={() => setExpanded(!expanded)}
    >
      <span className="text-indigo-400 font-mono shrink-0 mt-0.5">{icon}</span>
      <div className="min-w-0 flex-1">
        <span className="text-indigo-300 font-medium">{block.name}</span>
        {!expanded && block.input && (
          <span className="text-gray-500 ml-2 truncate inline-block max-w-[400px] align-bottom">
            {block.input.slice(0, 80)}
          </span>
        )}
        {expanded && block.input && (
          <pre className="text-gray-400 mt-1 whitespace-pre-wrap break-all text-[11px] max-h-40 overflow-y-auto">
            {block.input}
          </pre>
        )}
      </div>
    </div>
  );
}

function ThinkingActivity({ block }: { block: ThinkingBlock }) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div
      className="flex items-start gap-2 px-3 py-1.5 rounded text-xs cursor-pointer hover:bg-white/5 transition-colors"
      onClick={() => setExpanded(!expanded)}
    >
      <span className="text-amber-400 shrink-0 mt-0.5">{'\u25C6'}</span>
      <div className="min-w-0 flex-1">
        <span className="text-amber-300 font-medium">Thinking</span>
        {!expanded && (
          <span className="text-gray-500 ml-2">
            {block.thinking.slice(0, 80)}...
          </span>
        )}
        {expanded && (
          <pre className="text-gray-400 mt-1 whitespace-pre-wrap text-[11px] max-h-60 overflow-y-auto">
            {block.thinking}
          </pre>
        )}
      </div>
    </div>
  );
}

function MessageBubble({ msg }: { msg: ChatMessage }) {
  if (msg.type === 'user') {
    return (
      <div className="flex justify-end">
        <div className="bg-indigo-600/20 border border-indigo-500/30 rounded-lg px-4 py-2 max-w-[80%]">
          <p className="text-sm text-gray-200 whitespace-pre-wrap">{msg.text}</p>
        </div>
      </div>
    );
  }

  if (msg.type === 'assistant') {
    const textBlocks = msg.blocks.filter((b): b is TextBlock => b.type === 'text');
    const thinkingBlocks = msg.blocks.filter((b): b is ThinkingBlock => b.type === 'thinking');
    const toolBlocks = msg.blocks.filter((b): b is ToolUseBlock => b.type === 'tool_use');

    return (
      <div className="space-y-1">
        {thinkingBlocks.map((b, i) => (
          <ThinkingActivity key={`t-${i}`} block={b} />
        ))}
        {toolBlocks.map((b, i) => (
          <ToolActivity key={`tool-${i}`} block={b} />
        ))}
        {textBlocks.map((b, i) => (
          <div key={`txt-${i}`} className="agent-response bg-[#12121f] border border-gray-800/60 rounded-xl px-6 py-5 max-w-[92%] prose prose-invert prose-sm leading-relaxed
            prose-headings:text-gray-50 prose-headings:font-bold prose-headings:tracking-tight
            prose-h1:text-xl prose-h1:mt-0 prose-h1:mb-4 prose-h1:pb-3 prose-h1:border-b prose-h1:border-indigo-500/20
            prose-h2:text-[15px] prose-h2:mt-6 prose-h2:mb-2.5 prose-h2:text-indigo-300 prose-h2:font-bold
            prose-h3:text-sm prose-h3:mt-5 prose-h3:mb-1.5 prose-h3:text-indigo-200/80
            prose-p:text-gray-300 prose-p:my-2 prose-p:leading-relaxed
            prose-strong:text-gray-100 prose-strong:font-semibold
            prose-em:text-gray-400
            prose-li:text-gray-300 prose-li:my-1 prose-li:leading-relaxed
            prose-ul:my-2 prose-ol:my-2
            prose-table:w-full prose-table:text-xs prose-table:my-3 prose-table:border-collapse
            prose-thead:bg-gray-800/50 prose-thead:border-b prose-thead:border-gray-600
            prose-th:text-gray-300 prose-th:font-semibold prose-th:px-3 prose-th:py-2 prose-th:text-left prose-th:border-gray-700
            prose-td:text-gray-300 prose-td:px-3 prose-td:py-2 prose-td:border-gray-700/50 prose-td:border-b
            prose-tr:border-b prose-tr:border-gray-800/50
            prose-hr:border-gray-700/50 prose-hr:my-4
            prose-blockquote:border-l-2 prose-blockquote:border-indigo-500/50 prose-blockquote:bg-indigo-500/5 prose-blockquote:text-gray-400 prose-blockquote:pl-4 prose-blockquote:py-1 prose-blockquote:my-3 prose-blockquote:rounded-r
            prose-code:text-indigo-300 prose-code:bg-indigo-500/10 prose-code:px-1.5 prose-code:py-0.5 prose-code:rounded prose-code:text-xs prose-code:font-medium
            prose-pre:bg-[#0d0d1a] prose-pre:border prose-pre:border-gray-800/50 prose-pre:rounded-lg prose-pre:my-3
            prose-a:text-indigo-400 prose-a:no-underline hover:prose-a:text-indigo-300 hover:prose-a:underline
            prose-img:rounded-lg prose-img:my-3">
            {(() => {
              // Split off "Sources" footer for compact rendering
              const sourcesMatch = b.text.match(/\n(?:#{1,3}\s*)?Sources:?\s*\n/i);
              if (!sourcesMatch || sourcesMatch.index === undefined) {
                return <ReactMarkdown remarkPlugins={[remarkGfm]}>{b.text}</ReactMarkdown>;
              }
              const mainText = b.text.slice(0, sourcesMatch.index);
              const sourcesText = b.text.slice(sourcesMatch.index + sourcesMatch[0].length);
              return (
                <>
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{mainText}</ReactMarkdown>
                  <div className="mt-4 pt-3 border-t border-gray-700/40">
                    <p className="text-[10px] uppercase tracking-wider text-gray-500 font-semibold mb-2">Sources</p>
                    <div className="flex flex-wrap gap-x-3 gap-y-1">
                      {sourcesText.split('\n').filter(l => l.trim()).map((line, j) => {
                        const clean = line.replace(/^[-*]\s*/, '').trim();
                        if (!clean) return null;
                        // Try to extract markdown link [text](url)
                        const linkMatch = clean.match(/\[([^\]]+)\]\(([^)]+)\)/);
                        if (linkMatch) {
                          return <a key={j} href={linkMatch[2]} target="_blank" rel="noopener noreferrer" className="text-[11px] text-gray-500 hover:text-indigo-400 transition-colors">{linkMatch[1]}</a>;
                        }
                        return <span key={j} className="text-[11px] text-gray-500">{clean}</span>;
                      })}
                    </div>
                  </div>
                </>
              );
            })()}
          </div>
        ))}
      </div>
    );
  }

  if (msg.type === 'result') {
    return (
      <div className="flex items-center gap-3 text-[11px] text-gray-500 px-2 py-1">
        <span>{(msg.duration_ms / 1000).toFixed(1)}s</span>
        <span>{msg.num_turns} turns</span>
        {msg.total_cost_usd > 0 && <span>${msg.total_cost_usd.toFixed(4)}</span>}
      </div>
    );
  }

  if (msg.type === 'error') {
    return (
      <div className="bg-red-900/20 border border-red-500/30 rounded-lg px-4 py-2">
        <p className="text-sm text-red-400">{msg.message}</p>
      </div>
    );
  }

  return null;
}

// --- Session sidebar ---

interface SessionItem {
  session_id: string;
  title: string;
  last_modified: string;
  created_at: string;
}

function SessionList({ sessions, activeId, onSelect, onDelete, isLoading }: {
  sessions: SessionItem[];
  activeId: string | null;
  onSelect: (id: string) => void;
  onDelete: (id: string) => void;
  isLoading: boolean;
}) {
  if (isLoading) {
    return <p className="text-[11px] text-gray-600 px-2 py-4 text-center">Loading...</p>;
  }

  if (sessions.length === 0) {
    return <p className="text-[11px] text-gray-600 px-2 py-4 text-center">No past sessions</p>;
  }

  return (
    <div className="space-y-0.5">
      {sessions.map((s) => (
        <div
          key={s.session_id}
          className={`flex items-center gap-2 px-2 py-1.5 rounded text-xs cursor-pointer group transition-colors ${
            s.session_id === activeId ? 'bg-indigo-500/10 text-indigo-300' : 'text-gray-400 hover:bg-white/5 hover:text-gray-300'
          }`}
          onClick={() => onSelect(s.session_id)}
        >
          <div className="flex-1 min-w-0">
            <p className="truncate">{s.title}</p>
            <p className="text-[10px] text-gray-600">{formatSessionDate(s.last_modified || s.created_at)}</p>
          </div>
          <button
            onClick={(e) => { e.stopPropagation(); onDelete(s.session_id); }}
            className="opacity-0 group-hover:opacity-100 text-gray-600 hover:text-red-400 transition-all shrink-0 px-1"
            title="Delete session"
          >
            &times;
          </button>
        </div>
      ))}
    </div>
  );
}

// --- Main component ---

export function Agent() {
  const queryClient = useQueryClient();
  const { data: sessions = [], isLoading: sessionsLoading } = useAgentSessions();
  const deleteMutation = useDeleteSession();

  const [activeSessionId, setActiveSessionId] = useState<string | null>(
    () => sessionStorage.getItem(SESSION_STORAGE_KEY)
  );
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [model, setModel] = useState(MODELS[0].id);
  const [isConnected, setIsConnected] = useState(false);
  const [isRunning, setIsRunning] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const wsRef = useRef<WebSocket | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const reconnectTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const reconnectAttempts = useRef(0);
  // Tracks whether this component has had a WS streaming interaction.
  // When true, we own the messages array via WS and ignore API data.
  // Resets on session switch / new session / unmount.
  const hasStreamed = useRef(false);

  // Persist active session ID in sessionStorage (tab-scoped)
  useEffect(() => {
    if (activeSessionId) {
      sessionStorage.setItem(SESSION_STORAGE_KEY, activeSessionId);
    } else {
      sessionStorage.removeItem(SESSION_STORAGE_KEY);
    }
  }, [activeSessionId]);

  // Load messages for active session from API (on mount or session switch)
  const { data: sessionData, isFetching: isFetchingHistory } = useSessionMessages(activeSessionId);

  // Apply API data only when sessionData changes (new fetch result) and
  // we haven't streamed in this mount. Once WS streaming starts, the WS
  // owns the messages array until a session switch resets hasStreamed.
  useEffect(() => {
    if (sessionData && sessionData.messages && !hasStreamed.current) {
      setMessages(sessionData.messages as ChatMessage[]);
    }
  }, [sessionData]);

  // Auto-resize textarea when input changes (e.g. from skill card click)
  useEffect(() => {
    if (inputRef.current) {
      const t = inputRef.current;
      t.style.height = 'auto';
      t.style.height = Math.min(t.scrollHeight, 120) + 'px';
    }
  }, [input]);

  const scrollToBottom = useCallback(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [messages, scrollToBottom]);

  // WebSocket setup with auto-reconnect
  const connectWs = useCallback(() => {
    // Clear any pending reconnect
    if (reconnectTimer.current) {
      clearTimeout(reconnectTimer.current);
      reconnectTimer.current = null;
    }

    wsRef.current?.close();
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/api/v1/agent/chat`;
    const ws = new WebSocket(wsUrl);
    wsRef.current = ws;

    ws.onopen = () => {
      setIsConnected(true);
      reconnectAttempts.current = 0;
    };

    ws.onclose = () => {
      setIsConnected(false);
      setIsRunning(false);

      // Auto-reconnect with exponential backoff (max 30s)
      const delay = Math.min(1000 * 2 ** reconnectAttempts.current, 30000);
      reconnectAttempts.current++;
      reconnectTimer.current = setTimeout(() => {
        if (wsRef.current?.readyState !== WebSocket.OPEN) {
          connectWs();
        }
      }, delay);
    };

    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data) as ChatMessage;

        // Don't add system messages to the visible array — they're invisible
        // and would prevent the empty-state skill cards from showing
        if (msg.type === 'system') {
          if ('session_id' in msg && msg.session_id) {
            setActiveSessionId(msg.session_id);
            queryClient.invalidateQueries({ queryKey: ['agent', 'sessions'] });
          }
          return;
        }

        setMessages((prev) => [...prev, msg]);

        if (msg.type === 'result' && 'session_id' in msg && msg.session_id) {
          setActiveSessionId(msg.session_id);
        }

        if (msg.type === 'result' || msg.type === 'error') {
          setIsRunning(false);
          queryClient.invalidateQueries({ queryKey: ['agent', 'sessions'] });
        }
      } catch {
        // ignore parse errors
      }
    };

    return ws;
  }, [queryClient]);

  useEffect(() => {
    connectWs();
    return () => {
      if (reconnectTimer.current) clearTimeout(reconnectTimer.current);
      wsRef.current?.close();
    };
  }, [connectWs]);

  // Start a new session — no need to reconnect WS, just reset state
  const startNewSession = useCallback(() => {
    setActiveSessionId(null);
    setMessages([]);
    hasStreamed.current = false;
  }, []);

  // Switch to an existing session — no WS reconnect needed
  const switchSession = useCallback((id: string) => {
    setActiveSessionId(id);
    setMessages([]);
    hasStreamed.current = false;
    queryClient.invalidateQueries({ queryKey: ['agent', 'session', id] });
    setShowHistory(false);
  }, [queryClient]);

  // Delete (archive) a session
  const deleteSession = useCallback((id: string) => {
    deleteMutation.mutate(id);
    if (id === activeSessionId) {
      setActiveSessionId(null);
      setMessages([]);
      hasStreamed.current = false;
    }
  }, [activeSessionId, deleteMutation]);

  const sendMessage = useCallback(() => {
    const text = input.trim();
    if (!text || !wsRef.current || wsRef.current.readyState !== WebSocket.OPEN || isRunning) return;

    setMessages((prev) => [...prev, { type: 'user', text }]);
    wsRef.current.send(JSON.stringify({
      message: text,
      model,
      ...(activeSessionId ? { session_id: activeSessionId } : {}),
    }));
    setInput('');
    setIsRunning(true);
    hasStreamed.current = true;

    setTimeout(() => inputRef.current?.focus(), 50);
  }, [input, isRunning, activeSessionId, model]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  return (
    <div className="flex h-[calc(100vh-7rem)] gap-3">
      {/* Session sidebar */}
      <div className={`${showHistory ? 'block' : 'hidden'} lg:block w-56 shrink-0 border-r border-gray-800 pr-3 overflow-y-auto`}>
        <div className="flex items-center justify-between mb-2">
          <span className="text-[11px] font-medium text-gray-500 uppercase tracking-wider">History</span>
          <button
            onClick={startNewSession}
            className="text-[11px] text-indigo-400 hover:text-indigo-300 transition-colors"
          >
            + New
          </button>
        </div>
        <SessionList
          sessions={sessions}
          activeId={activeSessionId}
          onSelect={switchSession}
          onDelete={deleteSession}
          isLoading={sessionsLoading}
        />
      </div>

      {/* Main chat area */}
      <div className="flex flex-col flex-1 min-w-0">
        {/* Header */}
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setShowHistory(!showHistory)}
              className="lg:hidden text-gray-500 hover:text-gray-300 transition-colors"
              title="Toggle history"
            >
              &#x2630;
            </button>
            <h1 className="text-lg font-bold text-gray-200">Research Agent</h1>
            <div className="flex items-center gap-1.5">
              <span
                className={`w-2 h-2 rounded-full ${isConnected ? 'bg-emerald-500' : 'bg-red-500'}`}
              />
              <span className="text-[11px] text-gray-500">
                {isRunning ? 'working...' : isConnected ? 'ready' : 'disconnected'}
              </span>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <select
              value={model}
              onChange={(e) => setModel(e.target.value)}
              disabled={isRunning}
              className="bg-[#1a1a2e] border border-gray-700 rounded px-2 py-1 text-xs text-gray-300 focus:outline-none focus:border-indigo-500/50 disabled:opacity-50"
            >
              {MODELS.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.label} ({m.cost})
                </option>
              ))}
            </select>
            <button
              onClick={startNewSession}
              className="text-xs text-gray-500 hover:text-gray-300 transition-colors px-2 py-1 rounded border border-gray-700 hover:border-gray-600"
            >
              New chat
            </button>
          </div>
        </div>

        {/* Messages area */}
        <div className="flex-1 overflow-y-auto space-y-3 pr-1 min-h-0">
          {isFetchingHistory && messages.length === 0 && (
            <div className="flex items-center justify-center h-full text-gray-500 text-sm">
              Loading session...
            </div>
          )}

          {!isFetchingHistory && messages.length === 0 && (
            <div className="flex flex-col items-center justify-center h-full text-gray-600 gap-5">
              <div className="text-4xl">&#x25C8;</div>
              <div className="text-center">
                <p className="text-sm font-medium text-gray-400 mb-1">Cortex Research Agent</p>
                <p className="text-xs max-w-md text-gray-500">
                  AI-powered trading analyst. Pick a skill or ask anything.
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2 w-full max-w-2xl">
                {[
                  { skill: 'Research', icon: '\u{1F50D}', desc: 'Deep-dive on any asset', example: 'Research TSLA — earnings outlook, key levels, and catalysts' },
                  { skill: 'Market Scan', icon: '\u{1F4E1}', desc: 'Find best opportunities now', example: 'Scan the market for the best trading opportunities right now' },
                  { skill: 'Trade Setup', icon: '\u{1F3AF}', desc: 'Entry, stop, targets with R:R', example: 'Give me a trade setup for BTCUSD' },
                  { skill: 'Macro Analysis', icon: '\u{1F30D}', desc: 'Rates, DXY, VIX, liquidity', example: 'What is the current macro environment and how should I position?' },
                  { skill: 'Post-Mortem', icon: '\u{1F4CA}', desc: 'Review past trade accuracy', example: 'Analyze how our BTCUSD recommendations performed — what worked and what failed?' },
                ].map((s) => (
                  <button
                    key={s.skill}
                    onClick={() => {
                      setInput(s.example);
                      setTimeout(() => inputRef.current?.focus(), 50);
                    }}
                    className="flex items-start gap-3 text-left border border-gray-700/50 rounded-lg px-3 py-2.5 hover:border-indigo-500/40 hover:bg-indigo-500/5 transition-colors group"
                  >
                    <span className="text-lg mt-0.5 shrink-0">{s.icon}</span>
                    <div className="min-w-0">
                      <p className="text-xs font-medium text-gray-300 group-hover:text-indigo-300 transition-colors">{s.skill}</p>
                      <p className="text-[11px] text-gray-500 truncate">{s.desc}</p>
                    </div>
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((msg, i) => (
            <MessageBubble key={i} msg={msg} />
          ))}

          {isRunning && (
            <div className="flex items-center gap-2 px-3 py-2 text-xs text-gray-500">
              <span className="inline-block w-1.5 h-1.5 rounded-full bg-indigo-400 animate-pulse" />
              Agent is working...
            </div>
          )}

          <div ref={bottomRef} />
        </div>

        {/* Input area */}
        <div className="mt-3 border-t border-gray-800 pt-3">
          <div className="flex gap-2">
            <textarea
              ref={inputRef}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder={isRunning ? 'Agent is working...' : 'Ask the research agent...'}
              disabled={isRunning || !isConnected}
              rows={1}
              className="flex-1 bg-[#1a1a2e] border border-gray-700 rounded-lg px-4 py-2.5 text-sm text-gray-200 placeholder-gray-600 resize-none focus:outline-none focus:border-indigo-500/50 disabled:opacity-50 transition-colors"
              style={{ minHeight: '42px', maxHeight: '120px' }}
            />
            <button
              onClick={sendMessage}
              disabled={!input.trim() || isRunning || !isConnected}
              className="bg-indigo-600 hover:bg-indigo-500 disabled:bg-gray-700 disabled:text-gray-500 text-white px-4 rounded-lg text-sm font-medium transition-colors shrink-0"
            >
              Send
            </button>
          </div>
          <p className="text-[10px] text-gray-600 mt-1.5 px-1">
            Shift+Enter for new line. Agent can read files, search the web, and run commands.
          </p>
        </div>
      </div>
    </div>
  );
}
