// Shapes mirror the backend Pydantic models.

export type Role = "learner" | "instructor" | "admin";

export interface UserPublic {
  id: number;
  email: string;
  display_name: string;
  role: Role;
  is_active: boolean;
  created_at: string;
}

export interface SystemCheckItem {
  component: string;
  status: "ok" | "warn" | "down" | "disabled";
  detail: string;
  hint: string;
}

export interface LabSessionAdminView {
  id: number;
  user_id: number;
  user_email: string;
  task_id: string;
  device_serial: string | null;
  device_leased?: boolean;
  device_shared?: boolean;
  queue_position?: number | null;
  devices_total?: number | null;
  expires_at: string;
}

export interface RosterEntry {
  id: number;
  email: string;
  display_name: string;
  role: Role;
  tasks_passed: number;
  tasks_total: number;
  total_score: number;
}

export interface InstanceConfig {
  solo_mode: boolean;
  registration_open: boolean;
  lab_enabled: boolean;
  lab_allow_device_hosted: boolean;
  lab_emulator_image: string;
  lab_emulator_adb_port: number;
  lab_emulator_serial: string;
  lab_emulator_boot_timeout_sec: number;
  // Runtime tuning (admin-configurable; no redeploy)
  lab_session_ttl_min: number;
  lab_mem_limit: string;
  lab_cpu_limit: string;
  lab_pids_limit: number;
  lab_stream_url: string;
  grading_job_timeout_sec: number;
  mentor_rate_limit_per_hour: number;
  ai_fallback_configured: boolean;
  ai_fallback_provider: "anthropic" | "openai" | null;
  ai_fallback_masked: string | null;
  ai_fallback_base_url: string | null;
  ai_fallback_model: string | null;
}

export interface UserAdminView {
  id: number;
  email: string;
  display_name: string;
  role: Role;
  is_active: boolean;
  created_at: string;
}

export interface TaskManageView {
  id: string;
  title: string;
  module: string;
  order_index: number;
  domain: string;
  difficulty: number;
  time_estimate_min: number;
  objective: string;
  success_type: SuccessType;
  grader_status: string;
  is_reference: boolean;
  is_published: boolean;
  instructor_edited: boolean;
  source: string;
  submission_schema: Record<string, unknown>;
  expected_value: string;
  hints: Record<string, string>;
  has_target_apk: boolean;
  artifact_count: number;
}

export interface TaskUpdate {
  title?: string;
  module?: string;
  order_index?: number;
  difficulty?: number;
  time_estimate_min?: number;
  objective?: string;
  is_published?: boolean;
  hints?: { h1?: string; h2?: string; h3?: string; solution?: string };
  expected_value?: string;
  success_type?: string;
  submission_schema?: Record<string, unknown>;
}

export interface TaskCreate {
  id: string;
  title: string;
  module: string;
  domain: string;
  success_type: "flag" | "static_assert";
  objective?: string;
  difficulty?: number;
  time_estimate_min?: number;
  masvs?: string[];
  order_index?: number;
  submission_schema?: Record<string, unknown>;
  expected_value: string;
  hints?: { h1?: string; h2?: string; h3?: string; solution?: string };
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
}

export type SuccessType =
  | "flag"
  | "static_assert"
  | "frida_assert"
  | "network_assert"
  | "patch_assert";
export type NodeState = "locked" | "available" | "passed";

export interface TaskSummary {
  id: string;
  title: string;
  module: string;
  order_index: number;
  domain: string;
  masvs: string[];
  difficulty: number;
  prereqs: string[];
  success_type: SuccessType;
  time_estimate_min: number;
  is_reference: boolean;
  grader_status: "implemented" | "todo";
}

export interface TaskDetail extends TaskSummary {
  mastg_refs: string[];
  objective: string;
  submission_schema: Record<string, unknown>;
  hint_count: number;
  hint_tier_used: number;
}

export interface SkillNode {
  id: string;
  title: string;
  module: string;
  domain: string;
  difficulty: number;
  prereqs: string[];
  success_type: SuccessType;
  masvs: string[];
  is_reference: boolean;
  state: NodeState;
  best_score: number;
  attempts: number;
}

export interface ModuleInfo {
  id: string;
  name: string;
  story: string;
  /** Task ids in story order. */
  tasks: string[];
  /** Each task's place in the story. */
  beats: Record<string, string>;
}

export interface SkillMap {
  nodes: SkillNode[];
  recommended_task_id: string | null;
  engagement: { title?: string; story?: string };
  modules: ModuleInfo[];
}

export interface SessionReview {
  commands: { cmd: string; ok: boolean; reason: string | null; error: string | null; output_lines: number }[];
  summary: { commands: number; failed: number; steps_done: number; steps_total: number; hints_used: number };
  verdict: "efficient" | "good" | "needs work" | null;
  feedback: { kind: "good" | "tip"; text: string }[];
}

export interface CheckResult {
  name: string;
  passed: boolean;
  detail: string;
}

// A structured artifact backing the verdict (log, trace, timeline, note).
export interface EvidenceItem {
  label: string;
  kind: string;
  content: string;
}

export type SubmissionStatus = "queued" | "running" | "passed" | "failed" | "error";

export interface Submission {
  id: number;
  task_id: string;
  success_type: SuccessType;
  status: SubmissionStatus;
  evidence: string;
  checks: CheckResult[];
  evidence_bundle: EvidenceItem[];
  score: number;
  ai_generated?: boolean;
  error: string | null;
  job_id: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface HintResponse {
  tier: number;
  content: string;
  source: "ai" | "static";
  is_solution: boolean;
}

export type Provider = "anthropic" | "openai";

export interface ApiKeyStatus {
  configured: boolean;
  provider: Provider | null;
  masked_key: string | null;
  base_url: string | null;
  model: string | null;
  last_validated_at: string | null;
}

export interface DomainMastery {
  domain: string;
  tasks_total: number;
  tasks_passed: number;
  avg_score: number;
  highest_difficulty_cleared: number;
}

export interface ModuleProgress {
  module: string;
  tasks_total: number;
  tasks_passed: number;
}

export interface TaskStat {
  task_id: string;
  title: string;
  module: string;
  domain: string;
  difficulty: number;
  success_type: string;
  status: "passed" | "attempted" | "not_started";
  best_score: number;
  attempts: number;
  hint_tier_used: number;
  time_to_solve_sec: number | null;
  last_activity: string | null;
  passed_at: string | null;
}

export interface ProfileStats {
  display_name: string;
  tasks_passed: number;
  tasks_total: number;
  total_score: number;
  total_attempts: number;
  total_hints_used: number;
  tasks_attempted: number;
  completion_pct: number;
  pass_rate: number;
  avg_attempts_per_pass: number;
  highest_difficulty_cleared: number;
  avg_time_to_solve_min: number;
  masvs_covered: string[];
  first_active: string | null;
  last_active: string | null;
  domains: DomainMastery[];
  modules: ModuleProgress[];
  tasks: TaskStat[];
}

// ── interactive lab workspace ─────────────────────────────────────────────

export interface LabSession {
  id: number;
  task_id: string;
  status: string;
  device_serial: string | null;
  device_leased?: boolean;
  device_shared?: boolean;
  /** 1-based place in line while no device is free. */
  queue_position?: number | null;
  devices_total?: number | null;
  expires_at: string;
  stream_url: string | null;
}

export interface LabAgent {
  ts: number;
  serial: string;
  device_online: boolean;
  screen: "grpc" | "adb" | null;
  width: number;
  height: number;
  proxy_port: number;
  proxy_alive: boolean;
}

export interface LabStage {
  key: string;
  label: string;
  state: "todo" | "running" | "done" | "error";
  detail: string;
}

export interface LabStatus {
  session: LabSession;
  agent: LabAgent | null;
  prep: { state: "queued" | "running" | "ready" | "error"; stages: LabStage[]; error: string | null } | null;
  terminal: boolean;
  workdir: string;
}

export interface LabStep {
  title: string;
  body: string;
  tool: "device" | "terminal" | "proxy" | "files" | null;
  cmd: string | null;
  auto: boolean;
  done: boolean;
}

export interface LabMission {
  chapter: { number: string; name: string; story: string; beat: string } | null;
  briefing: string;
  steps: LabStep[];
  solved: boolean;
}

export interface ProxyFlowSummary {
  id: number;
  ts: number;
  source: "device" | "repeater";
  method: string;
  scheme: string;
  host: string;
  port: number;
  path: string;
  status: number | null;
  state: "pending" | "intercepted" | "done" | "dropped" | "error" | "tunnel";
  size: number | null;
  duration_ms: number | null;
  edited: boolean | null;
}

export interface ProxyFlow extends ProxyFlowSummary {
  http_version: string;
  req_headers: [string, string][];
  req_body: string;
  reason?: string;
  resp_headers?: [string, string][];
  resp_body?: string;
  error?: string;
}

/** A shareable certificate link for one passed submission. */
export interface CertificateLink {
  id: string;
  path: string;
}

/** The public, re-verified view of a shared certificate. */
export interface CertificateView {
  id: string;
  valid: boolean;
  reason: string;
  key_id: string;
  issued_at: string | null;
  learner: string;
  task: { id: string | null; title: string | null; masvs: string[]; method: string };
  submitted_at: string | null;
  graded_at: string | null;
  passed: boolean;
  summary: string;
  checks: { name: string; passed: boolean }[];
  evidence: { label: string; kind: string; sha256: string }[];
}

export type MentorTool = "hint" | "explain" | "ai_attempt" | "review";

export interface MentorCard {
  type: MentorTool | "notice";
  content: string;
  tier?: number | null;
  is_solution?: boolean;
  submission_id?: number | null;
  field?: string | null;
  candidate?: string | null;
}

export interface MentorChatResponse {
  reply: string;
  card: MentorCard | null;
  read_terminal: boolean;
}
