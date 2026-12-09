import { CockpitItem, Ticket } from './types';

/** Everything the advisor reads on screen is worded here, in plain English. */

const INTENT: Record<string, string> = {
  service_booking: 'Wants to book a service',
  reschedule: 'Wants to change the appointment',
  cancel: 'Wants to cancel the appointment',
  pickup_drop: 'Wants car pick-up or drop',
  complaint: 'Complaint',
  insurance_renewal: 'Insurance renewal',
  payment_query: 'Question about a bill or payment',
  status_query: 'Asking if the car is ready',
  other: 'Other message',
};

const PROBLEM: Record<string, string> = {
  periodic_service: 'Regular service',
  brakes: 'Brakes',
  ac: 'Air conditioner',
  engine: 'Engine',
  electrical: 'Electrical',
  battery: 'Battery',
  tyres: 'Tyres',
  body_paint: 'Body or paint',
  noise_vibration: 'Noise or shaking',
  other: 'Other',
  none: 'Not mentioned',
};

const INTEREST: Record<string, string> = {
  new_car: 'buying a new car',
  exchange: 'exchanging their old car',
  accessories: 'car accessories',
  extended_warranty: 'extended warranty',
  none: '',
};

export const intentText = (v: string) => INTENT[v] ?? 'Other message';
export const problemText = (v: string) => PROBLEM[v] ?? 'Not mentioned';
export const interestText = (v: string) => INTEREST[v] ?? '';
export const urgencyText = (v: Ticket['urgency']) => ({ high: 'Urgent', medium: 'Normal', low: 'Can wait' })[v];
export const moodText = (v: Ticket['mood']) =>
  ({ angry: 'Angry', frustrated: 'Unhappy', neutral: 'Calm', positive: 'Happy' })[v];

export function friendlyDate(iso: string): string {
  const d = new Date(`${iso}T12:00:00`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short' });
}

export const slotText = (s: NonNullable<Ticket['requested_slot']>) => `${friendlyDate(s.date)}, ${s.window}`;

export type Tone = 'red' | 'amber' | 'green' | 'slate';

export interface NextStep {
  tone: Tone;
  /** Short chip shown in the queue list. */
  chip: string;
  /** The one thing to do, as a sentence. */
  title: string;
  /** One or two short lines of help. */
  detail: string;
  /** True when a person must call/take over (shows the take-over button prominently). */
  needsPerson: boolean;
}

export function nextStep(item: CockpitItem): NextStep {
  const t = item.ticket;
  if (!t) {
    return { tone: 'slate', chip: 'Not checked', title: 'Check this chat', detail: 'The assistant has not read this chat yet.', needsPerson: false };
  }
  if (item.handover_status === 'handed_to_human') {
    return { tone: 'slate', chip: 'You took over', title: 'You are handling this chat', detail: 'The assistant will not act on it any more.', needsPerson: false };
  }
  if (t.escalation.escalate) {
    const why = {
      legal_threat: 'They talk about the police or a court case. A senior person should speak to them today.',
      safety_risk: 'The car may be unsafe to drive. Ask them to stop driving it and bring it in.',
      angry: 'They are very upset. A calm call from a senior person works best.',
      none: 'A person should look at this chat.',
    }[t.escalation.reason];
    return { tone: 'red', chip: 'Call now', title: 'Call this customer now', detail: why, needsPerson: true };
  }
  if (t.needs_human || item.llm_failed) {
    return {
      tone: 'amber',
      chip: 'Please check',
      title: 'Please read this chat and reply yourself',
      detail: item.llm_failed
        ? 'The assistant could not read this chat in time, so nothing was booked.'
        : 'The assistant was not sure what the customer wants, so nothing was booked.',
      needsPerson: true,
    };
  }
  if (t.booking.status === 'booked' && t.requested_slot) {
    return { tone: 'green', chip: 'Booked', title: `Booked for ${slotText(t.requested_slot)}`, detail: 'Send the customer a short message to confirm the time.', needsPerson: false };
  }
  if (t.booking.status === 'awaiting_customer') {
    return t.requested_slot
      ? { tone: 'amber', chip: 'Waiting for customer', title: 'Ask the customer for another time', detail: `${slotText(t.requested_slot)} is full or the workshop is closed. Nothing is booked yet.`, needsPerson: false }
      : { tone: 'amber', chip: 'Waiting for customer', title: 'Ask the customer which day and time suit them', detail: 'The day or time is not clear yet. Nothing is booked.', needsPerson: false };
  }
  const reply = {
    status_query: 'Reply with the latest on their car.',
    payment_query: 'Reply with the bill details.',
    complaint: 'Reply and listen to what went wrong.',
    insurance_renewal: 'Reply with the renewal details.',
    cancel: 'Confirm that the appointment is cancelled.',
  } as Record<string, string>;
  return { tone: 'slate', chip: 'Reply', title: 'Reply to the customer', detail: reply[t.intent] ?? 'No booking is needed.', needsPerson: false };
}

/** Short colour chips for the queue list (most important first). */
export function queueChips(item: CockpitItem): { text: string; tone: Tone }[] {
  const t = item.ticket;
  const chips: { text: string; tone: Tone }[] = [];
  const step = nextStep(item);
  chips.push({ text: step.chip, tone: step.tone });
  if (t?.sales_lead.is_lead) chips.push({ text: 'Sales chance', tone: 'amber' });
  if (t?.injection_detected) chips.push({ text: 'Odd message', tone: 'slate' });
  return chips;
}
