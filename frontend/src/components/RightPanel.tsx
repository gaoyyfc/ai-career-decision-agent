import { useState, useRef, useEffect } from 'react';
import { Send, Bot, User, Lightbulb } from 'lucide-react';
import type { MatchPipelineResult, ChatMessage } from '../types';

interface Props {
  profileId: number;
  matchResult: MatchPipelineResult | null;
}

const SUGGESTED_QUESTIONS = [
  '为什么这个岗位适合我？',
  '我的能力缺口是什么？',
  '如何修改简历提高匹配度？',
  '面试可能会问什么？',
  '帮我搜索更多匹配的岗位',
];

export default function RightPanel({ profileId, matchResult }: Props) {
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      role: 'assistant',
      content: '你好！我是你的 AI 求职助手。你可以问我关于岗位匹配、简历优化、面试准备等问题。也可以直接点击下方的快捷问题。',
    },
  ]);
  const [input, setInput] = useState('');
  const [isStreaming, setIsStreaming] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  // Update greeting when match result changes
  useEffect(() => {
    if (matchResult && matchResult.results?.length > 0) {
      const topResult = matchResult.results[0];
      setMessages(prev => [
        prev[0],
        {
          role: 'assistant',
          content: `已完成 ${matchResult.results.length} 个岗位的匹配分析！最佳匹配：${topResult.company_name} - ${topResult.position_title}（${topResult.scores.total_score}分）。有什么想深入了解的吗？`,
        },
      ]);
    }
  }, [matchResult]);

  const buildContextMessage = (): string => {
    let context = '';
    if (profileId) {
      context += `[当前用户 profile_id: ${profileId}] `;
    }
    if (matchResult?.results?.length) {
      const r = matchResult.results[0];
      context += `[最近分析岗位: ${r.company_name} ${r.position_title}, 匹配分: ${r.scores.total_score}] `;
    }
    return context;
  };

  const sendMessage = async (text: string) => {
    if (!text.trim() || isStreaming) return;

    const userMsg: ChatMessage = { role: 'user', content: text };
    setMessages(prev => [...prev, userMsg]);
    setInput('');
    setIsStreaming(true);

    const contextPrefix = buildContextMessage();

    try {
      const response = await fetch('/v1/chat/completions', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          model: 'default',
          messages: [
            { role: 'system', content: '你是一个专业的求职助手。请基于用户的候选人画像和匹配分析结果回答问题。回答要简洁、有条理、可操作。' },
            ...messages.slice(1).map(m => ({ role: m.role, content: m.content })),
            { role: 'user', content: contextPrefix + text },
          ],
          stream: true,
        }),
      });

      const reader = response.body?.getReader();
      if (!reader) throw new Error('No reader');

      const decoder = new TextDecoder();
      let assistantContent = '';
      setMessages(prev => [...prev, { role: 'assistant', content: '' }]);

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        const chunk = decoder.decode(value, { stream: true });
        const lines = chunk.split('\n').filter(l => l.startsWith('data: '));

        for (const line of lines) {
          const data = line.slice(6);
          if (data === '[DONE]') continue;
          try {
            const parsed = JSON.parse(data);
            const delta = parsed.choices?.[0]?.delta?.content;
            if (delta) {
              assistantContent += delta;
              setMessages(prev => {
                const copy = [...prev];
                copy[copy.length - 1] = { role: 'assistant', content: assistantContent };
                return copy;
              });
            }
          } catch {
            // skip parse errors
          }
        }
      }
    } catch (e) {
      console.error('Chat error:', e);
      setMessages(prev => [...prev, {
        role: 'assistant',
        content: '抱歉，连接出现问题。请确认后端服务是否已启动。',
      }]);
    } finally {
      setIsStreaming(false);
    }
  };

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="px-4 py-3 border-b border-border shrink-0">
        <div className="flex items-center gap-2">
          <Bot size={18} className="text-primary" />
          <span className="font-semibold text-sm text-text-primary">AI Copilot</span>
          {isStreaming && (
            <span className="ml-auto flex items-center gap-1 text-xs text-primary">
              <div className="w-1.5 h-1.5 bg-primary rounded-full animate-pulse" />
              思考中
            </span>
          )}
        </div>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {messages.map((msg, i) => (
          <div key={i} className={`flex gap-3 ${msg.role === 'user' ? 'flex-row-reverse' : ''}`}>
            <div className={`w-7 h-7 rounded-full flex items-center justify-center shrink-0 ${
              msg.role === 'assistant' ? 'bg-primary/10' : 'bg-surface-tertiary'
            }`}>
              {msg.role === 'assistant' ? (
                <Bot size={14} className="text-primary" />
              ) : (
                <User size={14} className="text-text-muted" />
              )}
            </div>
            <div className={`max-w-[85%] px-3 py-2 rounded-xl text-sm leading-relaxed ${
              msg.role === 'assistant'
                ? 'bg-surface-secondary text-text-primary'
                : 'bg-primary text-white'
            }`}>
              {msg.content || (isStreaming && i === messages.length - 1 ? (
                <div className="flex gap-1">
                  <div className="w-1.5 h-1.5 bg-text-muted rounded-full animate-bounce" style={{ animationDelay: '0ms' }} />
                  <div className="w-1.5 h-1.5 bg-text-muted rounded-full animate-bounce" style={{ animationDelay: '150ms' }} />
                  <div className="w-1.5 h-1.5 bg-text-muted rounded-full animate-bounce" style={{ animationDelay: '300ms' }} />
                </div>
              ) : null)}
            </div>
          </div>
        ))}
        <div ref={messagesEndRef} />
      </div>

      {/* Suggested Questions */}
      {messages.length <= 2 && (
        <div className="px-4 pb-2 shrink-0">
          <div className="flex items-center gap-1 text-xs text-text-muted mb-2">
            <Lightbulb size={12} /> 快捷问题
          </div>
          <div className="flex flex-wrap gap-1.5">
            {SUGGESTED_QUESTIONS.map((q, i) => (
              <button
                key={i}
                onClick={() => sendMessage(q)}
                className="px-2.5 py-1.5 bg-surface-secondary text-text-secondary text-xs rounded-lg hover:bg-primary/10 hover:text-primary transition-colors"
              >
                {q}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Input */}
      <div className="p-4 border-t border-border shrink-0">
        <div className="flex gap-2">
          <input
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && !e.shiftKey && sendMessage(input)}
            placeholder="输入你的问题..."
            className="flex-1 px-3 py-2 text-sm border border-border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary"
          />
          <button
            onClick={() => sendMessage(input)}
            disabled={!input.trim() || isStreaming}
            className="px-3 py-2 bg-primary text-white rounded-lg hover:bg-primary-dark disabled:opacity-50 transition-colors"
          >
            <Send size={16} />
          </button>
        </div>
      </div>
    </div>
  );
}
