export type TaskState =
  | "CREATED"
  | "PLANNED"
  | "READY"
  | "RUNNING"
  | "BLOCKED"
  | "REVIEW"
  | "APPROVAL_REQUIRED"
  | "COMPLETED"
  | "FAILED"
  | "CANCELLED";

export type AssetState =
  | "CONCEPT"
  | "IN_PROGRESS"
  | "REVIEW"
  | "APPROVED"
  | "REJECTED"
  | "DEPRECATED";

export interface ProjectSummary {
  project_id: string;
  name: string;
  genre: string;
  engine: string;
  workspace_path: string;
  status: string;
}

export interface AgentProfile {
  id: string;
  name: string;
  department: string;
  model_tier: string;
  allowed_tools: string[];
}

export interface WorkflowRun {
  run_id: string;
  project_id: string;
  request_text: string;
  status: string;
  current_stage: string;
  started_at: string;
  completed_at?: string | null;
}
