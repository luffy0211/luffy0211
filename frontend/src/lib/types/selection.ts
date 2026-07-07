export interface SelectionTask {
  id: number;
  user_id: number;
  status: string;
  error_msg: string;
  progress_pct: number;
  result_json: string;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
}

export interface SelectionTaskListResponse {
  total: number;
  items: SelectionTask[];
}
