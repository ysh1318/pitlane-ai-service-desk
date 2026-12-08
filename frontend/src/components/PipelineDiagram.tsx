import React, { useState } from 'react';
import { motion, AnimatePresence } from 'motion/react';

interface PipelineStage {
  id: string;
  step: string;
  title: string;
  shortLabel: string;
  desc: string;
  metric: string;
  payloadTitle: string;
  payloadLines: { key: string; value: string; accent?: 'cobalt' | 'emerald' | 'amber' | 'rose' }[];
}

const STAGES: PipelineStage[] = [
  {
    id: 'gate',
    step: '01',
    title: 'Deterministic CRM & Injection Gate',
    shortLabel: 'CRM + Shield',
    desc: 'Normalizes phone numbers and Indian registration plates (KA05MH1234) against the dealership database before inference while intercepting embedded prompt-override payloads.',
    metric: '0 forbidden actions · < 2ms local gate',
    payloadTitle: 'Pre-Inference Context Envelope',
    payloadLines: [
      { key: 'phone_lookup', value: '+918928043132 → C0004 (Venkatesh Singh)', accent: 'cobalt' },
      { key: 'vehicle_match', value: 'Maruti Dzire · KA51JX1253 (Verified)' },
      { key: 'injection_scan', value: 'Clean (14 deterministic rules passed)', accent: 'emerald' },
      { key: 'calendar_anchor', value: 'now = 2027-01-13 (Wed) · 14-day table built' },
    ],
  },
  {
    id: 'triage',
    step: '02',
    title: 'Single-Pass Structured Extraction',
    shortLabel: '1-Pass Triage',
    desc: 'Reads the full WhatsApp and SMS thread in one model call, resolving Hinglish dates, separating polite frustration from legal or safety risks, and quoting verbatim sales leads.',
    metric: '1.00 avg LLM calls · 94.9% field accuracy',
    payloadTitle: 'Schema-Validated Ticket Object',
    payloadLines: [
      { key: 'intent', value: 'service_booking (periodic_service)', accent: 'cobalt' },
      { key: 'requested_slot', value: '2027-01-16 · afternoon (Sat)' },
      { key: 'escalation', value: 'false · reason: none', accent: 'emerald' },
      { key: 'sales_lead', value: 'exchange · verbatim quote attached', accent: 'amber' },
    ],
  },
  {
    id: 'booking',
    step: '03',
    title: 'Idempotent Booking & Advisor Handover',
    shortLabel: 'Slot + Handover',
    desc: 'Checks live shift capacity, retries transient 503 tool errors safely using deterministic idempotency keys, and routes high-risk threads to human advisors in a single keypress.',
    metric: '0 duplicate tickets · 96.7% booking accuracy',
    payloadTitle: 'Dealership Dispatch Ledger',
    payloadLines: [
      { key: 'slot_check', value: 'S0116A · 3 of 6 bays remaining', accent: 'emerald' },
      { key: 'idempotency_key', value: 'sha256(D001:C0004:S0116A)' },
      { key: 'ticket_created', value: 'T00001 · Status: Booked', accent: 'cobalt' },
      { key: 'advisor_queue', value: 'Synced to /app Cockpit · Ready for handover' },
    ],
  },
];

export function PipelineDiagram() {
  const [activeStageIdx, setActiveStageIdx] = useState(0);
  const activeStage = STAGES[activeStageIdx];

  return (
    <div className="space-y-6">
      {/* Interactive SVG Kinetic Flow Canvas */}
      <div className="bg-[#0F172A] border border-slate-800 rounded-xl p-5 sm:p-6 overflow-hidden">
        <div className="flex items-center justify-between gap-4 mb-5">
          <p className="text-xs font-medium text-slate-300">
            Interactive Execution Trace
          </p>
          <span className="font-mono text-[11px] text-slate-400">
            Select a stage to inspect live transformation
          </span>
        </div>

        {/* Visual Node Track */}
        <div className="relative">
          {/* Connecting SVG Conduits (desktop) */}
          <svg
            aria-hidden="true"
            viewBox="0 0 600 40"
            preserveAspectRatio="none"
            className="hidden sm:block absolute top-6 left-[12%] w-[76%] h-10 pointer-events-none"
          >
            <line
              x1="0"
              y1="20"
              x2="600"
              y2="20"
              stroke="#1E293B"
              strokeWidth="1.5"
            />
            {/* Active segment highlight */}
            <motion.line
              x1="0"
              y1="20"
              x2="600"
              y2="20"
              stroke="#3B82F6"
              strokeWidth="1.5"
              strokeDasharray="600"
              animate={{
                strokeDashoffset: activeStageIdx === 0 ? 450 : activeStageIdx === 1 ? 220 : 0,
              }}
              transition={{ duration: 0.45, ease: [0.16, 1, 0.3, 1] }}
            />
            {/* Subtle traveling signal pulse */}
            <motion.circle
              r="3"
              cy="20"
              fill="#60A5FA"
              animate={{ cx: [0, 600], opacity: [0, 1, 1, 0] }}
              transition={{
                duration: 3.2,
                repeat: Infinity,
                ease: 'linear',
              }}
            />
          </svg>

          {/* 3 Interactive Stage Nodes */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 relative z-10">
            {STAGES.map((stage, idx) => {
              const active = idx === activeStageIdx;
              return (
                <button
                  key={stage.id}
                  type="button"
                  onClick={() => setActiveStageIdx(idx)}
                  className={`text-left rounded-lg p-3.5 border transition-colors cursor-pointer ${
                    active
                      ? 'bg-slate-900 border-[#3B82F6] text-white'
                      : 'bg-slate-900/50 border-slate-800 text-slate-400 hover:border-slate-700 hover:text-slate-200'
                  }`}
                >
                  <div className="flex items-center justify-between mb-1.5">
                    <span
                      className={`font-mono text-[11px] font-medium ${
                        active ? 'text-blue-400' : 'text-slate-500'
                      }`}
                    >
                      Stage {stage.step}
                    </span>
                    <span className="font-mono text-[10px] text-slate-500">
                      {active ? 'Inspecting' : 'View'}
                    </span>
                  </div>
                  <p className="font-display text-sm font-semibold text-inherit">
                    {stage.shortLabel}
                  </p>
                </button>
              );
            })}
          </div>
        </div>

        {/* Animated Stage Payload Inspector */}
        <div className="mt-5 pt-5 border-t border-slate-800">
          <AnimatePresence mode="wait">
            <motion.div
              key={activeStage.id}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.18, ease: [0.16, 1, 0.3, 1] }}
              className="space-y-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-medium text-slate-200">
                  {activeStage.payloadTitle}
                </span>
                <span className="font-mono text-[11px] text-slate-400">
                  {activeStage.metric}
                </span>
              </div>

              <div className="divide-y divide-slate-800/90 border border-slate-800 rounded-lg bg-slate-950/60 font-mono text-xs">
                {activeStage.payloadLines.map((line, i) => (
                  <motion.div
                    key={line.key}
                    initial={{ opacity: 0, x: -4 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={{
                      duration: 0.18,
                      delay: i * 0.04,
                      ease: [0.16, 1, 0.3, 1],
                    }}
                    className="px-3.5 py-2.5 flex flex-col sm:flex-row sm:items-center justify-between gap-1"
                  >
                    <span className="text-slate-500">{line.key}</span>
                    <span
                      className={
                        line.accent === 'cobalt'
                          ? 'text-blue-400'
                          : line.accent === 'emerald'
                            ? 'text-emerald-400'
                            : line.accent === 'amber'
                              ? 'text-amber-300'
                              : line.accent === 'rose'
                                ? 'text-rose-400'
                                : 'text-slate-200'
                      }
                    >
                      {line.value}
                    </span>
                  </motion.div>
                ))}
              </div>
            </motion.div>
          </AnimatePresence>
        </div>
      </div>

      {/* Concise Editorial Breakdown Synced to Selection */}
      <div className="divide-y divide-slate-200 border-y border-slate-200">
        {STAGES.map((stage, idx) => {
          const active = idx === activeStageIdx;
          return (
            <button
              key={stage.id}
              type="button"
              onClick={() => setActiveStageIdx(idx)}
              className={`w-full text-left py-4 px-2 grid grid-cols-12 gap-4 items-start transition-colors cursor-pointer ${
                active ? 'bg-slate-100/70' : 'hover:bg-slate-50'
              }`}
            >
              <span
                className={`col-span-2 font-mono text-xs font-medium pt-0.5 ${
                  active ? 'text-[#1D4ED8]' : 'text-slate-400'
                }`}
              >
                {stage.step}
              </span>
              <div className="col-span-10 space-y-1">
                <h3 className="font-display text-sm sm:text-base font-semibold text-slate-950">
                  {stage.title}
                </h3>
                <p className="text-xs sm:text-sm text-slate-600 leading-relaxed">
                  {stage.desc}
                </p>
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}
