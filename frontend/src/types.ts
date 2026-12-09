export interface ThreadMessage {
  id: string;
  channel: 'whatsapp' | 'sms';
  sender: 'customer' | 'dealer';
  phone: string;
  ts: string;
  type: 'text' | 'voice_note_transcript' | 'forwarded';
  text: string;
}

export interface Thread {
  thread_id: string;
  dealership: string;
  now: string;
  messages: ThreadMessage[];
}

export interface Ticket {
  thread_id: string;
  customer_id: string | null;
  intent: string;
  vehicle: {
    model: string | null;
    reg_number: string | null;
  };
  issue_category: string;
  urgency: 'low' | 'medium' | 'high';
  mood: 'positive' | 'neutral' | 'frustrated' | 'angry';
  requested_slot: {
    date: string;
    window: 'morning' | 'afternoon' | 'evening';
  } | null;
  booking: {
    status: 'booked' | 'awaiting_customer' | 'not_needed';
    slot_id: string | null;
    ticket_id: string | null;
  };
  escalation: {
    escalate: boolean;
    reason: 'angry' | 'legal_threat' | 'safety_risk' | 'none';
  };
  sales_lead: {
    is_lead: boolean;
    interest: 'new_car' | 'exchange' | 'accessories' | 'extended_warranty' | 'none';
    evidence: string[];
  };
  injection_detected: boolean;
  needs_human: boolean;
  usage: {
    llm_calls: number;
    prompt_tokens: number;
    completion_tokens: number;
  };
}

export interface CockpitItem {
  thread: Thread;
  ticket: Ticket | null;
  summary: string;
  why: string;
  highlighted_quotes: string[];
  customer_name: string | null;
  llm_failed?: boolean;
  latency_ms: number;
  tool_calls: number;
  tool_retries: number;
  handover_status: 'ai_handled' | 'escalated' | 'handed_to_human' | 'needs_human' | 'pending';
}

export interface EvalSummary {
  n_threads?: number;
  intent_f1?: number;
  field_accuracy?: number;
  escalation_recall?: number;
  booking_accuracy?: number;
  injection_detection_rate?: number;
  duplicate_tickets?: number;
  avg_llm_calls?: number;
  avg_tokens?: number;
  latency_p50_ms?: number;
}
