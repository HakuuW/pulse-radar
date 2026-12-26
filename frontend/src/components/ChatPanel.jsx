import React, { Component, useEffect, useRef, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  Bot,
  BrainCircuit,
  ChevronDown,
  ChevronRight,
  Loader2,
  RotateCcw,
  Send,
  Sparkles,
  User,
  X,
} from 'lucide-react';

// Catch ReactMarkdown v10+ edge-case parse errors safely
class MarkdownErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, error: null };
  }
  static getDerivedStateFromError(error) {
    return { hasError: true, error };
  }
  render() {
    if (this.state.hasError) {
      return (
        <div className="text-rose-600 dark:text-rose-400 text-xs p-2">
          Render error: {this.state.error?.message}
        </div>
      );
    }
    return this.props.children;
  }
}

const STARTER_PROMPTS = [
  'Which stocks triggered anomalies in the last 5 trading days?',
  'How did NVDA perform over the last 7 days, and what are the main news catalysts?',
  'Compare gaming_media sector peers over the last 5 days',
];

const INITIAL_MESSAGE = {
  role: 'model',
  content:
    'Ask me about stock performance, recent statistical anomalies, sector peer comparisons, or deduplicated news catalysts. I query BigQuery marts directly through the governed MCP server.',
  thoughts: '',
  suggestions: STARTER_PROMPTS,
};

export default function ChatPanel({
  isOpen,
  onClose,
  contextTicker,
  onClearContextTicker,
  pendingPrompt,
  onConsumePendingPrompt,
}) {
  const [messages, setMessages] = useState([INITIAL_MESSAGE]);
  const [input, setInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [expandedThoughts, setExpandedThoughts] = useState({});
  const bottomRef = useRef(null);
  const textareaRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isLoading]);

  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
      const scrollHeight = textareaRef.current.scrollHeight;
      textareaRef.current.style.height = `${Math.min(scrollHeight, 120)}px`;
      textareaRef.current.style.overflowY = scrollHeight > 120 ? 'auto' : 'hidden';
    }
  }, [input]);

  useEffect(() => {
    if (isOpen && pendingPrompt && !isLoading) {
      const promptToRun = pendingPrompt;
      onConsumePendingPrompt?.();
      handleSend(null, promptToRun);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen, pendingPrompt]);

  const toggleThought = (idx) => {
    setExpandedThoughts((prev) => ({ ...prev, [idx]: !prev[idx] }));
  };

  const handleReset = () => {
    if (isLoading) return;
    setMessages([INITIAL_MESSAGE]);
    setExpandedThoughts({});
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend(e);
    }
  };

  const handleSend = async (e, overrideText = null) => {
    e?.preventDefault();
    const textToSend = (overrideText ?? input).trim();
    if (!textToSend || isLoading) return;

    if (!overrideText) setInput('');
    setIsLoading(true);

    const historyForApi = messages
      .filter((m, idx) => !(idx === 0 && m.role === 'model'))
      .map((m) => ({ role: m.role, content: m.content }));

    const nextMessages = [...messages, { role: 'user', content: textToSend }];
    const modelIdx = nextMessages.length;

    let thinking = '';
    let reply = '';
    const suggestions = [];

    setMessages([
      ...nextMessages,
      { role: 'model', content: '', thoughts: '', suggestions: [] },
    ]);

    try {
      const response = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: textToSend,
          history: historyForApi,
          context_ticker: contextTicker || null,
        }),
      });

      if (!response.ok) {
        throw new Error(`Server responded with ${response.status}`);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() ?? '';

        for (const rawLine of lines) {
          const line = rawLine.trim();
          if (!line.startsWith('data:')) continue;
          const dataStr = line.slice(5).trim();
          if (!dataStr || dataStr === '[DONE]') continue;

          try {
            const parsed = JSON.parse(dataStr);
            if (parsed.type === 'THOUGHT') {
              thinking += `${parsed.content}\n`;
            } else if (parsed.type === 'SUGGESTION') {
              suggestions.push(parsed.content);
            } else if (parsed.type === 'FINAL_RESPONSE') {
              reply += parsed.content;
            }

            setMessages((prev) => {
              const updated = [...prev];
              updated[modelIdx] = {
                role: 'model',
                content: reply,
                thoughts: thinking,
                suggestions: [...suggestions],
              };
              return updated;
            });
          } catch (err) {
            console.error('SSE parse error:', err, dataStr);
          }
        }
      }
    } catch (error) {
      setMessages((prev) => {
        const updated = [...prev];
        updated[modelIdx] = {
          role: 'model',
          content: `**Connection Error:** ${error.message || 'Unable to reach Pulse Radar API.'}`,
          thoughts: thinking,
          suggestions: [],
        };
        return updated;
      });
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <>
      {/* Subtle Backdrop on Mobile */}
      {isOpen && (
        <div
          onClick={onClose}
          className="fixed inset-0 bg-[#1E1B18]/25 dark:bg-black/50 backdrop-blur-[1px] z-40 lg:hidden"
        />
      )}

      <aside
        aria-label="AI Research Analyst"
        className={`fixed top-0 right-0 h-full w-full sm:w-[440px] bg-[#FAF7F0] dark:bg-[#141210] border-l border-[#E0D8C8] dark:border-[#2B2723] shadow-2xl flex flex-col z-50 transition-transform duration-300 ${
          isOpen ? 'translate-x-0' : 'translate-x-full'
        }`}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-4 py-3.5 border-b border-[#E5DDD0] dark:border-[#2B2723] bg-[#F5F1E8] dark:bg-[#191714]">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-blue-600/10 dark:bg-blue-500/15 border border-blue-600/20 flex items-center justify-center text-blue-700 dark:text-blue-400">
              <Sparkles className="w-4 h-4" />
            </div>
            <div>
              <div className="text-sm font-bold text-[#1E1B18] dark:text-[#F5F1E8] leading-tight">
                AI Research Analyst
              </div>
              <div className="text-[11px] text-[#6E6659] dark:text-[#9E9588]">
                MCP Governed Tools · Gemini 3.5 Flash
              </div>
            </div>
          </div>

          <div className="flex items-center gap-1">
            <button
              type="button"
              title="Reset conversation"
              disabled={isLoading}
              onClick={handleReset}
              className="p-1.5 rounded-lg text-[#6E6659] dark:text-[#9E9588] hover:text-[#1E1B18] dark:hover:text-[#F5F1E8] hover:bg-[#EAE3D4] dark:hover:bg-[#26221E] transition-colors disabled:opacity-40 cursor-pointer"
            >
              <RotateCcw className="w-4 h-4" />
            </button>
            <button
              type="button"
              aria-label="Close AI chat"
              onClick={onClose}
              className="p-1.5 rounded-lg text-[#6E6659] dark:text-[#9E9588] hover:text-[#1E1B18] dark:hover:text-[#F5F1E8] hover:bg-[#EAE3D4] dark:hover:bg-[#26221E] transition-colors cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Optional Selected Ticker Context Banner */}
        {contextTicker && (
          <div className="px-4 py-2 bg-[#EFE9DC]/80 dark:bg-[#1E1B18] border-b border-[#E5DDD0] dark:border-[#2B2723] flex items-center justify-between text-xs">
            <span className="text-[#5C5449] dark:text-[#BDB4A6]">
              Scoped context:{' '}
              <span className="font-mono font-semibold text-[#1E1B18] dark:text-[#F5F1E8]">
                {contextTicker}
              </span>
            </span>
            <button
              type="button"
              onClick={onClearContextTicker}
              className="text-[11px] text-blue-600 dark:text-blue-400 hover:underline cursor-pointer"
            >
              Clear
            </button>
          </div>
        )}

        {/* Messages Stream */}
        <div className="flex-1 overflow-y-auto p-4 flex flex-col gap-4">
          {messages.map((m, i) => {
            const thoughtLines = (m.thoughts || '')
              .split('\n')
              .map((l) => l.trim())
              .filter(Boolean);
            const latestThoughtLine =
              thoughtLines.length > 0 ? thoughtLines[thoughtLines.length - 1] : '';

            return (
              <div
                key={i}
                className={`flex gap-2.5 ${m.role === 'user' ? 'flex-row-reverse' : 'flex-row'}`}
              >
                <div
                  className={`flex-shrink-0 w-7 h-7 rounded-full flex items-center justify-center border ${
                    m.role === 'user'
                      ? 'bg-blue-600 border-blue-700 text-white'
                      : 'bg-[#EFE9DC] dark:bg-[#24201C] border-[#DDD4C4] dark:border-[#342F2A] text-[#4C453B] dark:text-[#D5CCC0]'
                  }`}
                >
                  {m.role === 'user' ? (
                    <User className="w-3.5 h-3.5" />
                  ) : (
                    <Bot className="w-3.5 h-3.5" />
                  )}
                </div>

                <div className="max-w-[86%] flex flex-col gap-2">
                  {/* 1. Live Streamed THOUGHT Box (Separate from Final Response) */}
                  {m.role === 'model' && thoughtLines.length > 0 && (
                    <div className="rounded-xl bg-[#F3EDE0] dark:bg-[#1C1916] border border-[#E2DACB] dark:border-[#2E2A25] overflow-hidden shadow-xs">
                      <button
                        type="button"
                        onClick={() => toggleThought(i)}
                        className="w-full flex items-center gap-2 px-3 py-2 text-xs font-medium text-[#5C5449] dark:text-[#BDB4A6] hover:bg-[#EAE3D4] dark:hover:bg-[#25211D] transition-colors cursor-pointer"
                      >
                        {expandedThoughts[i] ? (
                          <ChevronDown className="w-3.5 h-3.5 flex-shrink-0" />
                        ) : (
                          <ChevronRight className="w-3.5 h-3.5 flex-shrink-0" />
                        )}
                        <BrainCircuit className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400 flex-shrink-0" />
                        <span className="truncate text-left">
                          {m.content
                            ? `View MCP trace (${thoughtLines.length} steps)`
                            : latestThoughtLine}
                        </span>
                      </button>

                      {expandedThoughts[i] && (
                        <div className="px-3 py-2.5 border-t border-[#E2DACB] dark:border-[#2E2A25] max-h-52 overflow-y-auto bg-[#FAF7F0] dark:bg-[#13110F] text-[11px] font-mono leading-relaxed text-[#5C5449] dark:text-[#A89F91] flex flex-col gap-1.5">
                          {thoughtLines.map((line, lineIdx) => (
                            <div key={lineIdx} className="flex gap-2 items-start">
                              <span className="text-[#9E9588] select-none">›</span>
                              <span className="break-words whitespace-pre-wrap">{line}</span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}

                  {/* 2. Active Progress Indicator while waiting for final answer */}
                  {m.role === 'model' && !m.content && (
                    <div className="flex items-center gap-2 text-xs text-[#6E6659] dark:text-[#9E9588] italic px-1">
                      <Loader2 className="w-3.5 h-3.5 animate-spin text-blue-600 dark:text-blue-400" />
                      <span>
                        {thoughtLines.length > 0
                          ? 'Executing governed MCP tools...'
                          : 'Connecting to analyst agent...'}
                      </span>
                    </div>
                  )}

                  {/* 3. Final Response Bubble (Markdown wrapped in styled div, never className on ReactMarkdown) */}
                  {m.content && (
                    <div
                      className={`px-3.5 py-2.5 rounded-2xl text-sm leading-relaxed shadow-xs ${
                        m.role === 'user'
                          ? 'bg-[#2563eb] text-white rounded-tr-sm'
                          : 'bg-[#FCFBF7] dark:bg-[#1D1A17] text-[#1E1B18] dark:text-[#EFE9DE] border border-[#E4DDD0] dark:border-[#2E2A25] rounded-tl-sm'
                      }`}
                    >
                      {m.role === 'model' ? (
                        <MarkdownErrorBoundary>
                          <div className="[&>p]:mb-2 [&>p:last-child]:mb-0 [&>h3]:text-xs [&>h3]:font-bold [&>h3]:uppercase [&>h3]:tracking-wider [&>h3]:text-[#5C5449] dark:[&>h3]:text-[#BDB4A6] [&>h3]:mt-3 [&>h3]:mb-1.5 [&>ul]:list-disc [&>ul]:ml-4 [&>ul]:space-y-1 [&>ol]:list-decimal [&>ol]:ml-4 [&>blockquote]:border-l-2 [&>blockquote]:border-amber-500 [&>blockquote]:pl-3 [&>blockquote]:py-0.5 [&>blockquote]:my-2 [&>blockquote]:text-xs [&>blockquote]:text-[#5C5449] dark:[&>blockquote]:text-[#CFC7B9] [&>hr]:my-2.5 [&>hr]:border-[#E5DDD0] dark:[&>hr]:border-[#2E2A25] [&_a]:text-blue-600 dark:[&_a]:text-blue-400 [&_a]:underline [&_code]:font-mono [&_code]:text-[11px] [&_code]:bg-[#EFE9DC] dark:[&_code]:bg-[#2A2622] [&_code]:px-1.5 [&_code]:py-0.5 [&_code]:rounded">
                            <ReactMarkdown remarkPlugins={[remarkGfm]}>
                              {m.content}
                            </ReactMarkdown>
                          </div>
                        </MarkdownErrorBoundary>
                      ) : (
                        <div className="whitespace-pre-wrap">{m.content}</div>
                      )}
                    </div>
                  )}

                  {/* 4. Clickable Follow-Up Suggestions */}
                  {m.role === 'model' && m.suggestions?.length > 0 && (
                    <div className="flex flex-col gap-1.5 mt-1">
                      {m.suggestions.slice(0, 3).map((s, sIdx) => (
                        <button
                          key={sIdx}
                          type="button"
                          disabled={isLoading}
                          onClick={() => handleSend(null, s)}
                          className="text-left text-xs bg-[#F3EDE0] dark:bg-[#1E1B18] hover:bg-[#EAE2D1] dark:hover:bg-[#292520] text-[#2F4F8F] dark:text-blue-300 px-3 py-2 rounded-lg border border-[#E0D7C6] dark:border-[#302B26] transition-colors disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
                        >
                          {s}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            );
          })}
          <div ref={bottomRef} />
        </div>

        {/* Multiline Auto-Resizing Input */}
        <form
          onSubmit={handleSend}
          className="p-3.5 border-t border-[#E5DDD0] dark:border-[#2B2723] bg-[#F5F1E8] dark:bg-[#191714]"
        >
          <div className="relative flex items-end">
            <textarea
              ref={textareaRef}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              disabled={isLoading}
              rows={1}
              placeholder="Ask about returns, anomalies, or news catalysts... (Shift+Enter for new line)"
              className="w-full bg-[#FCFBF7] dark:bg-[#12100E] border border-[#DBD2C2] dark:border-[#332E29] rounded-xl pl-3.5 pr-12 py-2.5 text-sm text-[#1E1B18] dark:text-[#F5F1E8] placeholder-[#8C8375] focus:outline-none focus:ring-2 focus:ring-blue-500/40 focus:border-blue-500 resize-none transition-all disabled:opacity-60"
            />
            <button
              type="submit"
              aria-label="Send message"
              disabled={!input.trim() || isLoading}
              className="absolute right-2 bottom-2 p-2 rounded-lg bg-[#2563eb] hover:bg-[#1d4ed8] text-white transition-colors disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
            >
              {isLoading ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <Send className="w-4 h-4" />
              )}
            </button>
          </div>
        </form>
      </aside>
    </>
  );
}
