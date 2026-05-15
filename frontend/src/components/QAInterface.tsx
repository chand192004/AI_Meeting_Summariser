import React, { useMemo, useState } from 'react';
import { AlertCircle, Bot, Loader2, MessageCircle, Send, Sparkles, User } from 'lucide-react';
import api from '../api';
import { AssistantAnswerSection, QuestionResponse, VideoData } from '../types';

interface QAInterfaceProps {
  video: VideoData;
}

interface Message {
  id: string;
  type: 'user' | 'assistant';
  content: string;
  timestamp: Date;
  relevantChunks?: string[];
  sections?: AssistantAnswerSection[];
  followUpQuestions?: string[];
  grounded?: boolean;
}

const QAInterface: React.FC<QAInterfaceProps> = ({ video }) => {
  const [messages, setMessages] = useState<Message[]>([]);
  const [inputValue, setInputValue] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState('');

  const suggestedQuestions = useMemo(() => ([
    'Can you give me the big picture from this meeting?',
    'What decisions were actually made here?',
    'What follow-up work came out of this discussion?',
    'Who seemed most involved in the main issue?',
    'Which parts of the meeting best support that answer?',
  ]), []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!inputValue.trim() || isLoading) {
      return;
    }

    const userMessage: Message = {
      id: Date.now().toString(),
      type: 'user',
      content: inputValue.trim(),
      timestamp: new Date(),
    };

    setMessages((prev) => [...prev, userMessage]);
    setInputValue('');
    setIsLoading(true);
    setError('');

    try {
      const response = await api.post<QuestionResponse>('/ask-question', {
        video_id: video.video_id,
        question: userMessage.content,
      });

      const assistantMessage: Message = {
        id: `${Date.now()}-assistant`,
        type: 'assistant',
        content: response.data.answer,
        timestamp: new Date(),
        relevantChunks: response.data.relevant_chunks,
        sections: response.data.answer_sections,
        followUpQuestions: response.data.follow_up_questions,
        grounded: response.data.grounded,
      };

      setMessages((prev) => [...prev, assistantMessage]);
    } catch (err) {
      console.error('Error asking question:', err);
      setError('Failed to get an answer. Please try again.');
      setMessages((prev) => [
        ...prev,
        {
          id: `${Date.now()}-error`,
          type: 'assistant',
          content: 'Sorry, I could not answer that question right now.',
          timestamp: new Date(),
          grounded: false,
        },
      ]);
    } finally {
      setIsLoading(false);
    }
  };

  const formatTime = (date: Date) => date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

  if (video.status !== 'completed') {
    return (
      <div className="mx-auto max-w-5xl rounded-lg border border-slate-200 bg-white p-6">
        <div className="py-12 text-center">
          <AlertCircle className="mx-auto mb-4 h-16 w-16 text-slate-400" />
          <h3 className="text-lg font-semibold">Meeting is still processing</h3>
          <p className="mt-2 text-sm text-slate-600">Wait for the transcript and summary to finish before using the assistant.</p>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto grid max-w-6xl gap-6 lg:grid-cols-[minmax(0,1.2fr)_340px]">
      <section className="rounded-lg border border-slate-200 bg-white p-6">
        <div className="mb-6">
          <p className="text-sm font-medium text-blue-700">Meeting assistant</p>
          <h2 className="mt-1 text-2xl font-semibold">Ask grounded questions about this recording</h2>
          <p className="mt-2 text-sm leading-6 text-slate-600">
            The assistant answers from the meeting transcript, keeps the tone natural, and shows the supporting evidence so you can trust what it says.
          </p>
        </div>

        <div className="mb-6 max-h-[34rem] space-y-4 overflow-y-auto rounded-lg bg-slate-50 p-4">
          {messages.length === 0 && (
            <div className="py-8 text-center">
              <MessageCircle className="mx-auto mb-4 h-12 w-12 text-slate-400" />
              <h3 className="text-lg font-semibold">Start with a real meeting question</h3>
              <p className="mt-2 text-sm text-slate-600">Try asking about decisions, ownership, blockers, next steps, or the moments that support a conclusion.</p>
            </div>
          )}

          {messages.map((message) => (
            <article key={message.id} className={`flex gap-3 ${message.type === 'user' ? 'justify-end' : 'justify-start'}`}>
              {message.type === 'assistant' && (
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-slate-900 text-white">
                  <Bot className="h-4 w-4" />
                </div>
              )}

              <div className={`max-w-3xl rounded-lg px-4 py-3 ${
                message.type === 'user' ? 'bg-slate-900 text-white' : 'bg-white text-slate-900 border border-slate-200'
              }`}>
                <p className="text-sm leading-6">{message.content}</p>

                {message.type === 'assistant' && message.sections?.length ? (
                  <div className="mt-4 space-y-3">
                    {message.sections.map((section, index) => (
                      <div key={`${message.id}-${index}`} className="rounded-md bg-slate-50 p-3">
                        <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{section.title}</p>
                        <p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-slate-700">{section.content}</p>
                      </div>
                    ))}
                  </div>
                ) : null}

                {message.relevantChunks?.length ? (
                  <div className="mt-4 rounded-md bg-blue-50 p-3">
                    <p className="text-xs font-semibold uppercase tracking-wide text-blue-700">Relevant meeting moments</p>
                    <div className="mt-2 space-y-2">
                      {message.relevantChunks.map((chunk, index) => (
                        <p key={index} className="text-sm leading-6 text-blue-900">
                          {chunk}
                        </p>
                      ))}
                    </div>
                  </div>
                ) : null}

                {message.followUpQuestions?.length ? (
                  <div className="mt-4">
                    <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Suggested follow-up</p>
                    <div className="mt-2 flex flex-wrap gap-2">
                      {message.followUpQuestions.map((question) => (
                        <button
                          key={question}
                          onClick={() => setInputValue(question)}
                          className="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-700 hover:bg-slate-200"
                        >
                          {question}
                        </button>
                      ))}
                    </div>
                  </div>
                ) : null}

                <div className="mt-3 flex items-center justify-between text-xs">
                  <span className={message.type === 'user' ? 'text-slate-300' : 'text-slate-500'}>
                    {formatTime(message.timestamp)}
                  </span>
                  {message.type === 'assistant' ? (
                    <span className={message.grounded ? 'text-emerald-600' : 'text-amber-600'}>
                      {message.grounded ? 'Grounded in transcript' : 'Limited context'}
                    </span>
                  ) : null}
                </div>
              </div>

              {message.type === 'user' && (
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-slate-200">
                  <User className="h-4 w-4 text-slate-700" />
                </div>
              )}
            </article>
          ))}

          {isLoading && (
            <div className="flex gap-3">
              <div className="flex h-8 w-8 items-center justify-center rounded-full bg-slate-900 text-white">
                <Loader2 className="h-4 w-4 animate-spin" />
              </div>
              <div className="rounded-lg border border-slate-200 bg-white px-4 py-3 text-sm text-slate-600">
                Thinking through the meeting...
              </div>
            </div>
          )}
        </div>

        {error && (
          <div className="mb-4 rounded-md border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="flex gap-2">
          <input
            type="text"
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            placeholder="Ask about decisions, ownership, follow-ups, evidence, or a specific discussion point"
            className="flex-1 rounded-md border border-slate-300 px-4 py-3 text-sm outline-none focus:border-slate-900"
            disabled={isLoading}
          />
          <button
            type="submit"
            disabled={!inputValue.trim() || isLoading}
            className="rounded-md bg-slate-900 px-4 py-3 text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isLoading ? <Loader2 className="h-5 w-5 animate-spin" /> : <Send className="h-5 w-5" />}
          </button>
        </form>
      </section>

      <aside className="space-y-6">
        <section className="rounded-lg border border-slate-200 bg-white p-6">
          <div className="flex items-center gap-2 text-blue-700">
            <Sparkles className="h-5 w-5" />
            <p className="text-sm font-medium">Good prompt starters</p>
          </div>
          <div className="mt-4 space-y-2">
            {suggestedQuestions.map((question) => (
              <button
                key={question}
                onClick={() => setInputValue(question)}
                className="w-full rounded-md bg-slate-50 px-4 py-3 text-left text-sm text-slate-700 hover:bg-slate-100"
              >
                {question}
              </button>
            ))}
          </div>
        </section>

        <section className="rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-600">
          <h3 className="text-base font-semibold text-slate-900">A good rhythm for long meetings</h3>
          <div className="mt-3 space-y-3">
            <p>Start broad with the big picture or the main decisions.</p>
            <p>Then narrow into one topic, one owner, or one follow-up thread.</p>
            <p>Use the supporting meeting moments and the transcript file when you need exact wording.</p>
          </div>
        </section>
      </aside>
    </div>
  );
};

export default QAInterface;
