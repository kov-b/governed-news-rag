// What travels between the page and the server. Only for the type checker: no browser ever loads this file.

export type Company = "acme_corp" | "beta_bank" | "global_public";
export type Role = "public" | "analyst" | "restricted";

/** A document that the visitor brought along. The page keeps it and sends it with each question. */
export interface OwnDocument {
  title: string;
  text: string;
  /** whose it is, never who is asking */
  company: "acme_corp" | "beta_bank";
  role: Role;
}

/** A source of the answer, checked on the server against what was really found. */
export interface Citation {
  index: number;
  title?: string;
  event_date?: string | null;
  source_type: string;
  source_uri?: string;
  access_role?: string;
}

export interface Summary {
  abstained: boolean;
  abstain_reason: string;
  flags: { abstain_reason_type?: string; asked_in_full?: string };
}

/** One question and all that came back. */
export interface Run {
  who: string;
  question: string;
  /** what went along with it */
  mine: OwnDocument | null;
  run_id: string;
  thread_id: string;
  answer: string;
  citations: Citation[];
  summary: Summary;
}

/** The events of `/stream` that the page uses. `src/gdelt_intel/api/agui_stream.py` has them all. */
export type StreamEvent =
  | { type: "RUN_STARTED"; runId: string; threadId: string }
  | { type: "STEP_STARTED" | "STEP_FINISHED"; stepName: string }
  | { type: "TOOL_CALL_RESULT"; content: string }
  | { type: "TEXT_MESSAGE_CONTENT"; delta: string }
  | { type: "CUSTOM"; name: "found"; value: string[] }
  | { type: "CUSTOM"; name: "citations"; value: Citation[] }
  | { type: "CUSTOM"; name: "run_summary"; value: Summary }
  | { type: "RUN_ERROR" };
