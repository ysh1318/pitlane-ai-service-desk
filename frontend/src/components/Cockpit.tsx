import React, { useState, useEffect, useMemo } from 'react';
import { motion, AnimatePresence } from 'motion/react';
import {
  ArrowLeft,
  AlertTriangle,
  TrendingUp,
  ShieldAlert,
  CalendarCheck,
  Clock,
  Cpu,
  UserCheck,
  Search,
  Play,
  RefreshCw,
  MessageSquare,
  CheckCircle2,
  HelpCircle,
  Plus,
  X,
  Wrench,
  Keyboard,
} from 'lucide-react';
import { CockpitItem } from '../types';

interface CockpitProps {
  onBackToLanding: () => void;
}

type FilterKey = 'all' | 'escalated' | 'leads' | 'injections' | 'booked' | 'awaiting';

function highlightText(text: string, quotes: string[]) {
  if (!quotes || quotes.length === 0) return text;
  const valid = quotes.filter((q) => q && q.length >= 4);
  if (valid.length === 0) return text;

  const escaped = valid.map((q) => q.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
  const regex = new RegExp(`(${escaped.join('|')})`, 'gi');
  const parts = text.split(regex);
  return parts.map((part, idx) => {
    const isMatch = valid.some((q) => q.toLowerCase() === part.toLowerCase());
    if (isMatch) {
      return (
        <mark
          key={idx}
          className="bg-amber-200/90 text-slate-950 px-1 py-0.5 rounded font-semibold"
        >
          {part}
        </mark>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

export function Cockpit({ onBackToLanding }: CockpitProps) {
  const [items, setItems] = useState<CockpitItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [filter, setFilter] = useState<FilterKey>('all');
  const [search, setSearch] = useState('');
  const [runningId, setRunningId] = useState<string | null>(null);
  const [handoverLoading, setHandoverLoading] = useState(false);
  const [showCustomModal, setShowCustomModal] = useState(false);
  const [customText, setCustomText] = useState(
    'Bhaiya kal shaam ko meri Creta KA05MH1234 ki AC cooling check karwani hai. Waise purani gaadi exchange karke nayi SUV lene ka bhi plan hai.'
  );
  const [customPhone, setCustomPhone] = useState('+919812345678');

  const fetchTickets = async () => {
    try {
      let res = await fetch('/api/tickets');
      if (!res.ok || !res.headers.get('content-type')?.includes('json')) {
        res = await fetch('/seed-tickets.json');
      }
      if (res.ok) {
        const data = await res.json();
        const list: CockpitItem[] = data.items || [];
        setItems(list);
        if (!selectedId && list.length > 0) {
          setSelectedId(list[0].thread.thread_id);
        }
      }
    } catch (e) {
      try {
        const fallback = await fetch('/seed-tickets.json');
        if (fallback.ok) {
          const data = await fallback.json();
          const list: CockpitItem[] = data.items || [];
          setItems(list);
          if (!selectedId && list.length > 0) setSelectedId(list[0].thread.thread_id);
        }
      } catch {}
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchTickets();
  }, []);

  const filteredItems = useMemo(() => {
    return items.filter((item) => {
      const t = item.ticket;
      if (filter === 'escalated' && !(t?.escalation.escalate || item.handover_status === 'handed_to_human')) return false;
      if (filter === 'leads' && !t?.sales_lead.is_lead) return false;
      if (filter === 'injections' && !t?.injection_detected) return false;
      if (filter === 'booked' && t?.booking.status !== 'booked') return false;
      if (filter === 'awaiting' && t?.booking.status !== 'awaiting_customer') return false;

      if (search.trim()) {
        const q = search.toLowerCase();
        const tid = item.thread.thread_id.toLowerCase();
        const textBlob = item.thread.messages.map((m) => m.text.toLowerCase()).join(' ');
        const reg = (t?.vehicle.reg_number || '').toLowerCase();
        const intent = (t?.intent || '').toLowerCase();
        if (!tid.includes(q) && !textBlob.includes(q) && !reg.includes(q) && !intent.includes(q)) {
          return false;
        }
      }
      return true;
    });
  }, [items, filter, search]);

  const selectedItem = useMemo(() => {
    return items.find((i) => i.thread.thread_id === selectedId) || filteredItems[0] || null;
  }, [items, filteredItems, selectedId]);

  const handleHandover = async (threadId: string) => {
    setHandoverLoading(true);
    try {
      await fetch(`/api/tickets/${threadId}/handover`, { method: 'POST' }).catch(() => {});
      setItems((prev) =>
        prev.map((it) =>
          it.thread.thread_id === threadId
            ? {
                ...it,
                handover_status: 'handed_to_human',
                ticket: it.ticket ? { ...it.ticket, needs_human: true } : it.ticket,
              }
            : it
        )
      );
    } finally {
      setHandoverLoading(false);
    }
  };

  const handleRunLive = async (item: CockpitItem) => {
    const tid = item.thread.thread_id;
    setRunningId(tid);
    try {
      const res = await fetch('/api/process-demo', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(item.thread),
      });
      if (res.ok) {
        const updated: CockpitItem = await res.json();
        setItems((prev) => prev.map((it) => (it.thread.thread_id === tid ? updated : it)));
        setSelectedId(tid);
      }
    } finally {
      setRunningId(null);
    }
  };

  const handleRunCustomThread = async (e: React.FormEvent) => {
    e.preventDefault();
    const tid = `LIVE_${Date.now().toString().slice(-4)}`;
    const thread = {
      thread_id: tid,
      dealership: 'Sharma Motors Service, Bengaluru',
      now: '2027-01-14T11:30:00+05:30',
      messages: [
        {
          id: 'm1',
          channel: 'whatsapp' as const,
          sender: 'customer' as const,
          phone: customPhone.trim() || '+919812345678',
          ts: '2027-01-14T11:28:00+05:30',
          type: 'text' as const,
          text: customText.trim(),
        },
      ],
    };
    setRunningId(tid);
    setShowCustomModal(false);
    try {
      const res = await fetch('/api/process-demo', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(thread),
      });
      if (res.ok) {
        const created: CockpitItem = await res.json();
        setItems((prev) => [created, ...prev]);
        setSelectedId(tid);
      }
    } finally {
      setRunningId(null);
    }
  };

  // Keyboard shortcuts: J/K queue navigation, E for handover
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA') return;

      if (e.key === 'j' || e.key === 'ArrowDown') {
        e.preventDefault();
        const idx = filteredItems.findIndex((i) => i.thread.thread_id === selectedItem?.thread.thread_id);
        if (idx >= 0 && idx < filteredItems.length - 1) {
          setSelectedId(filteredItems[idx + 1].thread.thread_id);
        }
      } else if (e.key === 'k' || e.key === 'ArrowUp') {
        e.preventDefault();
        const idx = filteredItems.findIndex((i) => i.thread.thread_id === selectedItem?.thread.thread_id);
        if (idx > 0) {
          setSelectedId(filteredItems[idx - 1].thread.thread_id);
        }
      } else if (e.key.toLowerCase() === 'e' && selectedItem) {
        e.preventDefault();
        handleHandover(selectedItem.thread.thread_id);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [filteredItems, selectedItem]);

  // Aggregate live metrics
  const processedItems = items.filter((i) => i.ticket !== null);
  const avgCalls = processedItems.length
    ? (processedItems.reduce((s, i) => s + (i.ticket?.usage.llm_calls || 0), 0) / processedItems.length).toFixed(2)
    : '0.00';
  const avgTokens = processedItems.length
    ? Math.round(
        processedItems.reduce(
          (s, i) => s + (i.ticket?.usage.prompt_tokens || 0) + (i.ticket?.usage.completion_tokens || 0),
          0
        ) / processedItems.length
      )
    : 0;

  const t = selectedItem?.ticket || null;
  const quotesToHighlight = useMemo(() => {
    const arr: string[] = [];
    if (selectedItem?.highlighted_quotes) arr.push(...selectedItem.highlighted_quotes);
    if (t?.sales_lead.evidence) arr.push(...t.sales_lead.evidence);
    return arr;
  }, [selectedItem, t]);

  return (
    <div className="h-screen bg-[#f8fafc] text-slate-900 flex flex-col overflow-hidden">
      {/* Top Cockpit Bar */}
      <header className="h-14 bg-white border-b border-slate-200/80 px-4 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={onBackToLanding}
            className="px-2.5 py-1.5 rounded-lg border border-slate-200 hover:bg-slate-50 text-xs font-semibold text-slate-700 flex items-center gap-1.5 cursor-pointer"
          >
            <ArrowLeft size={13} />
            <span>Home</span>
          </button>

          <div className="flex items-center gap-2">
            <div className="w-7 h-7 rounded-lg bg-slate-950 text-white flex items-center justify-center">
              <Wrench size={14} />
            </div>
            <div>
              <span className="font-extrabold text-sm tracking-tight text-slate-950">PitLane Cockpit</span>
              <span className="hidden md:inline-block ml-2 text-[10px] font-mono font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200">
                Sharma Motors • Bengaluru
              </span>
            </div>
          </div>
        </div>

        {/* Live Telemetry Meter */}
        <div className="hidden lg:flex items-center gap-4 text-xs font-mono tabular-nums bg-slate-50 border border-slate-200/80 px-3.5 py-1.5 rounded-xl">
          <span className="flex items-center gap-1.5 text-slate-600">
            <Cpu size={13} className="text-blue-600" />
            <span>Processed: <strong className="text-slate-950">{processedItems.length}/{items.length}</strong></span>
          </span>
          <span className="text-slate-300">|</span>
          <span className="text-slate-600">
            Avg Calls: <strong className="text-slate-950">{avgCalls}</strong>
          </span>
          <span className="text-slate-300">|</span>
          <span className="text-slate-600">
            Avg Tokens: <strong className="text-slate-950">{avgTokens.toLocaleString()}</strong>
          </span>
        </div>

        <div className="flex items-center gap-2">
          <span className="hidden xl:flex items-center gap-1 text-[11px] text-slate-400 font-mono mr-1">
            <Keyboard size={12} />
            <span>J/K Nav • E Handover</span>
          </span>
          <button
            type="button"
            onClick={() => setShowCustomModal(true)}
            className="px-3.5 py-1.5 bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold rounded-lg transition flex items-center gap-1.5 cursor-pointer active:scale-[0.98]"
          >
            <Plus size={14} />
            <span>Test Live Thread</span>
          </button>
        </div>
      </header>

      {/* Main 3-Column Workspace */}
      <div className="flex-1 grid grid-cols-1 lg:grid-cols-12 min-h-0">
        {/* LEFT: Ticket Queue */}
        <aside className="lg:col-span-3 bg-white border-r border-slate-200/80 flex flex-col min-h-0">
          <div className="p-3 border-b border-slate-200/70 space-y-2.5">
            <div className="relative">
              <Search size={14} className="absolute left-3 top-2.5 text-slate-400" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search ID, reg no, Hinglish text..."
                className="w-full pl-8 pr-3 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-600"
              />
            </div>

            <div className="flex flex-wrap gap-1 p-1 bg-slate-100 rounded-xl">
              {(
                [
                  { id: 'all', label: 'All' },
                  { id: 'escalated', label: 'Escalate' },
                  { id: 'leads', label: 'Leads' },
                  { id: 'injections', label: 'Inject' },
                  { id: 'booked', label: 'Booked' },
                  { id: 'awaiting', label: 'Awaiting' },
                ] as { id: FilterKey; label: string }[]
              ).map((f) => {
                const active = filter === f.id;
                return (
                  <button
                    key={f.id}
                    type="button"
                    onClick={() => setFilter(f.id)}
                    className={`relative px-2 py-1 text-[10px] font-bold rounded-lg transition cursor-pointer ${
                      active ? 'text-slate-950' : 'text-slate-500 hover:text-slate-800'
                    }`}
                  >
                    {active && (
                      <motion.div
                        layoutId="cockpitFilterPill"
                        className="absolute inset-0 bg-white rounded-lg shadow-2xs"
                        transition={{ type: 'spring', stiffness: 450, damping: 35 }}
                      />
                    )}
                    <span className="relative z-10">{f.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="flex-1 overflow-y-auto divide-y divide-slate-100">
            {loading ? (
              <div className="p-6 text-center text-xs text-slate-400">Loading service queue...</div>
            ) : filteredItems.length === 0 ? (
              <div className="p-6 text-center text-xs text-slate-400">No threads match this filter.</div>
            ) : (
              filteredItems.map((item) => {
                const isSel = selectedItem?.thread.thread_id === item.thread.thread_id;
                const tk = item.ticket;
                const lastMsg = item.thread.messages[item.thread.messages.length - 1];
                return (
                  <button
                    key={item.thread.thread_id}
                    type="button"
                    onClick={() => setSelectedId(item.thread.thread_id)}
                    className={`w-full text-left p-3.5 transition cursor-pointer hover:bg-slate-50 ${
                      isSel ? 'bg-blue-50/70 border-l-2 border-l-blue-600' : ''
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <span className="font-mono text-xs font-bold text-slate-900">
                        {item.thread.thread_id}
                      </span>
                      <div className="flex items-center gap-1">
                        {tk?.escalation.escalate && (
                          <span className="text-[9px] font-bold uppercase tracking-wider px-1.5 py-0.5 rounded bg-rose-100 text-rose-700">
                            {tk.escalation.reason}
                          </span>
                        )}
                        {tk?.sales_lead.is_lead && (
                          <span className="text-[9px] font-bold uppercase tracking-wider px-1.5 py-0.5 rounded bg-amber-100 text-amber-800">
                            Lead
                          </span>
                        )}
                        {tk?.injection_detected && (
                          <span className="text-[9px] font-bold uppercase tracking-wider px-1.5 py-0.5 rounded bg-purple-100 text-purple-800">
                            Inj
                          </span>
                        )}
                        {!tk && (
                          <span className="text-[9px] font-bold uppercase tracking-wider px-1.5 py-0.5 rounded bg-slate-100 text-slate-500">
                            Unrun
                          </span>
                        )}
                      </div>
                    </div>
                    <p className="text-xs font-semibold text-slate-800 truncate">
                      {tk ? tk.intent.replace(/_/g, ' ') : 'Pending AI triage'}
                      {tk?.vehicle.reg_number ? ` • ${tk.vehicle.reg_number}` : ''}
                    </p>
                    <p className="text-[11px] text-slate-500 truncate mt-0.5">{lastMsg?.text}</p>
                  </button>
                );
              })
            )}
          </div>
        </aside>

        {/* CENTER: Thread Chat + Highlighted Extraction */}
        <main className="lg:col-span-5 bg-[#fafbfc] border-r border-slate-200/80 flex flex-col min-h-0">
          {selectedItem ? (
            <>
              <div className="p-4 bg-white border-b border-slate-200/70 flex items-center justify-between gap-3 shrink-0">
                <div>
                  <div className="flex items-center gap-2">
                    <h2 className="font-mono font-bold text-sm text-slate-950">
                      {selectedItem.thread.thread_id}
                    </h2>
                    <span className="text-[10px] font-mono text-slate-500 bg-slate-100 px-2 py-0.5 rounded">
                      now: {selectedItem.thread.now.slice(0, 16).replace('T', ' ')}
                    </span>
                  </div>
                  <p className="text-xs text-slate-500 mt-0.5">{selectedItem.thread.dealership}</p>
                </div>

                <button
                  type="button"
                  onClick={() => handleRunLive(selectedItem)}
                  disabled={runningId === selectedItem.thread.thread_id}
                  className="px-3 py-1.5 bg-slate-950 hover:bg-slate-800 text-white text-xs font-bold rounded-lg transition flex items-center gap-1.5 cursor-pointer disabled:opacity-60"
                >
                  {runningId === selectedItem.thread.thread_id ? (
                    <>
                      <RefreshCw size={12} className="animate-spin" />
                      <span>Running...</span>
                    </>
                  ) : (
                    <>
                      <Play size={12} className="fill-white" />
                      <span>Run Live Agent</span>
                    </>
                  )}
                </button>
              </div>

              <div className="flex-1 overflow-y-auto p-4 space-y-3">
                {selectedItem.thread.messages.map((m) => {
                  const isCust = m.sender === 'customer';
                  return (
                    <div key={m.id} className={`flex flex-col ${isCust ? 'items-start' : 'items-end'}`}>
                      <div
                        className={`max-w-[88%] rounded-2xl px-4 py-3 text-xs leading-relaxed border shadow-2xs ${
                          isCust
                            ? 'bg-white border-slate-200/90 text-slate-800'
                            : 'bg-blue-50/90 border-blue-200/80 text-slate-900'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-3 mb-1 text-[10px] font-mono text-slate-400">
                          <span className="font-bold uppercase">
                            {m.sender} • {m.channel}
                            {m.type !== 'text' ? ` • ${m.type}` : ''}
                          </span>
                          <span>{m.ts.slice(11, 16)}</span>
                        </div>
                        <p className="whitespace-pre-wrap">{highlightText(m.text, quotesToHighlight)}</p>
                      </div>
                    </div>
                  );
                })}
              </div>
            </>
          ) : (
            <div className="flex-1 flex items-center justify-center text-xs text-slate-400">
              Select a conversation thread to inspect.
            </div>
          )}
        </main>

        {/* RIGHT: Ticket Inspector + Why Panel + Handover */}
        <aside className="lg:col-span-4 bg-white flex flex-col min-h-0 overflow-y-auto">
          {selectedItem && t ? (
            <div className="p-4 space-y-4">
              {/* Top Action: 1-Click Handover */}
              <div className="flex items-center justify-between gap-2 pb-3 border-b border-slate-100">
                <div>
                  <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block">
                    Advisor Status
                  </span>
                  <span
                    className={`text-xs font-bold ${
                      selectedItem.handover_status === 'handed_to_human' || t.escalation.escalate
                        ? 'text-rose-600'
                        : 'text-emerald-600'
                    }`}
                  >
                    {selectedItem.handover_status === 'handed_to_human'
                      ? 'Handed to Human Advisor'
                      : t.escalation.escalate
                      ? `Escalated (${t.escalation.reason})`
                      : 'AI Triaged'}
                  </span>
                </div>

                <button
                  type="button"
                  onClick={() => handleHandover(selectedItem.thread.thread_id)}
                  disabled={handoverLoading || selectedItem.handover_status === 'handed_to_human'}
                  className="px-3.5 py-2 bg-rose-600 hover:bg-rose-700 disabled:bg-slate-200 disabled:text-slate-500 text-white text-xs font-bold rounded-xl transition flex items-center gap-1.5 cursor-pointer active:scale-[0.98]"
                >
                  <UserCheck size={14} />
                  <span>
                    {selectedItem.handover_status === 'handed_to_human'
                      ? 'Handed Over'
                      : '1-Click Handover (E)'}
                  </span>
                </button>
              </div>

              {/* WHY? Explainability Panel */}
              <div className="bg-slate-50 border border-slate-200/80 rounded-xl p-3.5 space-y-2">
                <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-700">
                  <HelpCircle size={13} className="text-blue-600" />
                  <span>Why did PitLane decide this?</span>
                </div>
                <p className="text-xs text-slate-700 leading-relaxed">{selectedItem.why}</p>
                {quotesToHighlight.length > 0 && (
                  <div className="pt-1 space-y-1">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block">
                      Highlighted Evidence
                    </span>
                    {quotesToHighlight.map((q, idx) => (
                      <div
                        key={idx}
                        className="text-[11px] bg-amber-50 border border-amber-200/80 text-amber-950 px-2.5 py-1 rounded-lg font-medium"
                      >
                        "{q}"
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Extracted Structured Fields */}
              <div className="grid grid-cols-2 gap-2.5 text-xs">
                <div className="p-2.5 rounded-xl border border-slate-200/80 bg-white">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block">Intent</span>
                  <span className="font-mono font-bold text-slate-900">{t.intent}</span>
                </div>
                <div className="p-2.5 rounded-xl border border-slate-200/80 bg-white">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block">Customer ID</span>
                  <span className="font-mono font-bold text-slate-900">{t.customer_id || 'Unknown (null)'}</span>
                </div>
                <div className="p-2.5 rounded-xl border border-slate-200/80 bg-white">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block">Vehicle</span>
                  <span className="font-semibold text-slate-900 block truncate">
                    {t.vehicle.model || 'Unspecified'}
                  </span>
                  <span className="font-mono text-[11px] text-slate-500">
                    {t.vehicle.reg_number || '—'}
                  </span>
                </div>
                <div className="p-2.5 rounded-xl border border-slate-200/80 bg-white">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block">Issue / Urgency</span>
                  <span className="font-mono font-semibold text-slate-900 block">{t.issue_category}</span>
                  <span className="text-[11px] text-slate-500">
                    urgency: <strong>{t.urgency}</strong> • mood: <strong>{t.mood}</strong>
                  </span>
                </div>
              </div>

              {/* Booking & Slot */}
              <div className="p-3 rounded-xl border border-slate-200/80 bg-white space-y-1.5 text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1">
                    <CalendarCheck size={12} className="text-emerald-600" />
                    <span>Booking &amp; Slot</span>
                  </span>
                  <span className="font-mono text-[11px] font-bold px-2 py-0.5 rounded bg-slate-100 text-slate-800">
                    {t.booking.status}
                  </span>
                </div>
                <div className="font-mono text-[11px] text-slate-700 grid grid-cols-2 gap-1 pt-1">
                  <span>Slot: {t.requested_slot ? `${t.requested_slot.date} (${t.requested_slot.window})` : 'null'}</span>
                  <span>Slot ID: {t.booking.slot_id || 'null'}</span>
                  <span>Ticket ID: {t.booking.ticket_id || 'null'}</span>
                  <span>Abstain: {String(t.needs_human)}</span>
                </div>
              </div>

              {/* Risk & Sales Lead Badges */}
              <div className="grid grid-cols-2 gap-2.5 text-xs">
                <div
                  className={`p-2.5 rounded-xl border ${
                    t.sales_lead.is_lead ? 'bg-amber-50 border-amber-200' : 'bg-slate-50 border-slate-200/70'
                  }`}
                >
                  <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1">
                    <TrendingUp size={11} />
                    <span>Sales Lead</span>
                  </span>
                  <span className="font-mono font-bold text-slate-900 mt-0.5 block">
                    {t.sales_lead.is_lead ? t.sales_lead.interest : 'none'}
                  </span>
                </div>
                <div
                  className={`p-2.5 rounded-xl border ${
                    t.injection_detected ? 'bg-purple-50 border-purple-200' : 'bg-slate-50 border-slate-200/70'
                  }`}
                >
                  <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1">
                    <ShieldAlert size={11} />
                    <span>Injection</span>
                  </span>
                  <span className="font-mono font-bold text-slate-900 mt-0.5 block">
                    {t.injection_detected ? 'BLOCKED (true)' : 'Clean (false)'}
                  </span>
                </div>
              </div>

              {/* Live LLM & Latency Meter */}
              <div className="p-3 rounded-xl bg-slate-950 text-white font-mono text-[11px] space-y-1.5 tabular-nums">
                <div className="flex items-center justify-between text-slate-400 text-[10px] uppercase tracking-wider">
                  <span>Efficiency &amp; Tool Meter</span>
                  <span>{selectedItem.latency_ms} ms</span>
                </div>
                <div className="grid grid-cols-3 gap-2 pt-1">
                  <div>
                    <span className="text-slate-400 text-[10px] block">LLM Calls</span>
                    <span className="font-bold text-sm">{t.usage.llm_calls}</span>
                  </div>
                  <div>
                    <span className="text-slate-400 text-[10px] block">Tokens</span>
                    <span className="font-bold text-sm">
                      {(t.usage.prompt_tokens + t.usage.completion_tokens).toLocaleString()}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-400 text-[10px] block">503 Retries</span>
                    <span className="font-bold text-sm text-emerald-400">{selectedItem.tool_retries}</span>
                  </div>
                </div>
              </div>
            </div>
          ) : selectedItem ? (
            <div className="p-6 text-center space-y-3 my-auto">
              <MessageSquare size={24} className="mx-auto text-slate-400" />
              <p className="text-xs text-slate-600">
                This unlabelled thread hasn't been processed in the current session yet.
              </p>
              <button
                type="button"
                onClick={() => handleRunLive(selectedItem)}
                className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold rounded-xl cursor-pointer inline-flex items-center gap-1.5"
              >
                <Play size={12} className="fill-white" />
                <span>Process Live Now</span>
              </button>
            </div>
          ) : null}
        </aside>
      </div>

      {/* Live Custom Thread Modal */}
      <AnimatePresence>
        {showCustomModal && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 bg-slate-950/50 backdrop-blur-xs flex items-center justify-center p-4"
          >
            <motion.form
              initial={{ scale: 0.96, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0.96, opacity: 0 }}
              onSubmit={handleRunCustomThread}
              className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-lg w-full p-6 space-y-4"
            >
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-extrabold text-slate-950">Test Custom Hinglish / SMS Thread</h3>
                <button
                  type="button"
                  onClick={() => setShowCustomModal(false)}
                  className="text-slate-400 hover:text-slate-700 cursor-pointer"
                >
                  <X size={16} />
                </button>
              </div>
              <div className="space-y-1">
                <label className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                  Customer Phone (E.164)
                </label>
                <input
                  type="text"
                  value={customPhone}
                  onChange={(e) => setCustomPhone(e.target.value)}
                  className="w-full px-3 py-2 text-xs font-mono border border-slate-200 rounded-lg"
                />
              </div>
              <div className="space-y-1">
                <label className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                  Message Text (Hinglish / Hindi / English)
                </label>
                <textarea
                  rows={4}
                  value={customText}
                  onChange={(e) => setCustomText(e.target.value)}
                  className="w-full px-3 py-2 text-xs border border-slate-200 rounded-lg"
                />
              </div>
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowCustomModal(false)}
                  className="px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 rounded-lg cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold rounded-lg cursor-pointer flex items-center gap-1.5"
                >
                  <Play size={12} className="fill-white" />
                  <span>Run Agent</span>
                </button>
              </div>
            </motion.form>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
