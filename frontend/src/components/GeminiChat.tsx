'use client';

import { useState, useRef, useEffect } from 'react';
import { postQuery } from '@/lib/api';

interface ChatMsg {
  role: 'user' | 'ai';
  text: string;
  time: string;
}

function timeStamp() {
  const d = new Date();
  return `${d.getHours().toString().padStart(2, '0')}:${d.getMinutes().toString().padStart(2, '0')}`;
}

export default function GeminiChat() {
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' });
  }, [messages, loading]);

  const handleSend = async () => {
    if (!input.trim() || loading) return;
    const question = input.trim();
    setMessages(prev => [...prev, { role: 'user', text: question, time: timeStamp() }]);
    setInput('');
    setLoading(true);

    try {
      const data = await postQuery(question);
      setMessages(prev => [...prev, { role: 'ai', text: data.text || 'No response from Gemini.', time: timeStamp() }]);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Could not reach backend.';
      setMessages(prev => [...prev, { role: 'ai', text: msg, time: timeStamp() }]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex flex-col h-full">
      <h2 className="text-sm font-semibold tracking-wider uppercase text-slate-400 mb-3 flex items-center gap-2">
        <span className="text-blue-400">✦</span> Gemini Chat
      </h2>
      <div ref={scrollRef} className="flex-1 space-y-2 overflow-y-auto scrollbar-thin mb-3 max-h-40">
        {messages.length === 0 && (
          <p className="text-xs text-slate-600 italic">Ask Gemini about the simulation state...</p>
        )}
        {messages.map((msg, i) => (
          <div key={i} className={`flex gap-2 ${msg.role === 'user' ? 'justify-end' : 'justify-start'} animate-fade-in-up`}>
            {msg.role === 'ai' && (
              <span className="text-blue-400 mt-0.5 text-lg shrink-0">✦</span>
            )}
            <div className={`px-3 py-2.5 rounded-lg text-sm max-w-[85%] ${
              msg.role === 'user'
                ? 'bg-blue-600/30 text-blue-100 border border-blue-500/30'
                : 'bg-slate-800/50 text-slate-300 border border-slate-700/30'
            }`}>
              {msg.text}
              <span className="block text-[10px] text-slate-600 mt-1 text-right">{msg.time}</span>
            </div>
          </div>
        ))}
        {loading && (
          <div className="flex gap-2 justify-start animate-fade-in-up">
            <span className="text-blue-400 mt-0.5 text-lg">✦</span>
            <div className="px-3 py-2.5 rounded-lg text-sm bg-slate-800/50 text-slate-500 border border-slate-700/30 animate-pulse">
              Thinking...
            </div>
          </div>
        )}
      </div>
      <div className="flex gap-2">
        <input
          type="text"
          value={input}
          onChange={e => setInput(e.target.value)}
          onKeyDown={e => e.key === 'Enter' && handleSend()}
          placeholder="e.g. Which exit has highest throughput?"
          disabled={loading}
          className="flex-1 px-3 py-2.5 rounded-lg bg-slate-800/80 border border-slate-700/50 text-sm text-slate-200 placeholder-slate-600 focus:outline-none focus:ring-1 focus:ring-blue-500/50 disabled:opacity-50"
        />
        <button
          onClick={handleSend}
          disabled={loading}
          className="px-4 py-2.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-sm font-medium transition-colors disabled:opacity-50"
          title="Send (Enter)"
        >
          ➤
        </button>
      </div>
      <p className="text-[10px] text-slate-700 mt-1 text-right">Press Enter to send</p>
    </div>
  );
}
