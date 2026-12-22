export type WorkbenchTab = 'knowledge' | 'compute';
export type ThemeMode = 'dark' | 'light';
export type ZoomTier = 'macro' | 'meso' | 'micro';
export type DetailMode = 'auto' | ZoomTier;
export type ClaimKind = 'assumption' | 'analytic' | 'numeric' | 'question';
export type ClaimPriority = 'core' | 'supporting' | 'exploratory' | 'archived';
export type PriorityScope = 'all' | 'main';
export type CardTemplate =
  | 'statement_only'
  | 'regime_summary'
  | 'figure_split'
  | 'figure_wide'
  | 'figure_focus';

export interface PriorityCounts {
  core: number;
  supporting: number;
  exploratory: number;
  archived: number;
}

export interface GraphCounts {
  total?: number;
  verified?: number;
  stale?: number;
  proposed?: number;
  refuted?: number;
  superseded?: number;
  quarantined?: number;
  edges?: number;
  pending_proposals?: number;
  priority_counts?: PriorityCounts;
}

export interface OverviewData {
  project_name: string;
  domain: string;
  studies_count: number;
  runs_count: number;
  claims_count: number;
  stale_claims: number;
  edges_count: number;
  cluster_configured: boolean;
}

export interface ArtifactChip {
  kind: string;
  label: string;
  path?: string | null;
  target: string;
  line_start?: number | null;
  line_end?: number | null;
  role?: string | null;
  human_label?: string | null;
  anchor?: string | null;
  vscode_uri?: string | null;
  thumbnail_data_uri?: string | null;
  full_url?: string | null;
}

export interface FigurePreviewItem {
  path: string;
  name?: string;
  data_uri?: string | null;
  preview_url?: string | null;
  full_url?: string | null;
  width?: number | null;
  height?: number | null;
}

export interface GraphNode {
  id: string;
  title: string;
  kind: ClaimKind | string;
  status: string;
  priority?: ClaimPriority;
  priority_rationale?: string;
  spine_order?: number | null;
  topic: string;
  cluster?: string | null;
  summary?: string;
  takeaway: string;
  statement: string;
  regime?: Record<string, unknown>;
  regime_labels?: Record<string, string>;
  regime_chips: string[];
  artifacts: ArtifactChip[];
  figure_previews?: FigurePreviewItem[];
  plot_thumbnail?: string | null;
  card_template?: CardTemplate | null;
  tags: string[];
  x: number;
  y: number;
  layout_x?: number | null;
  layout_y?: number | null;
  pinned_layout?: boolean;
  curated_by?: string | null;
  user_locked?: boolean;
  updated_at?: string | null;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  kind: string;
  valence: number;
  note: string;
}

export interface ProposalChangeRow {
  op: string;
  target: string;
  field?: string;
  summary: string;
}

export interface ProposalOperation {
  op: string;
  source?: string;
  from?: string;
  target?: string;
  to?: string;
  kind?: string;
  edge_kind?: string;
  valence?: number;
  note?: string;
  node_id?: string;
  id?: string;
  claim_id?: string;
  node_ids?: string[];
  claim_ids?: string[];
  ids?: string[];
  title?: string;
  fields?: Record<string, unknown>;
  updates?: Record<string, unknown>;
  changes?: Record<string, unknown>;
  patch?: Record<string, unknown>;
  [key: string]: unknown;
}

export interface ProposalItem {
  proposal_id: string;
  title: string;
  rationale: string;
  clean_rationale?: string;
  affected_nodes?: string[];
  affected_titles?: string[];
  affected_count?: number;
  change_summaries?: ProposalChangeRow[];
  operations?: ProposalOperation[];
  concurrency_conflict?: boolean;
  unified_diff: string;
}

export interface WorkActivityItem {
  id: string;
  kind: 'agent' | 'compute';
  role: 'verify' | 'explore' | 'discuss' | 'curate' | 'sweep' | string;
  state: 'queued' | 'running' | 'waiting_input' | 'done' | 'failed';
  claim_ids: string[];
  title: string;
  summary?: string;
  source: 'acpira' | 'loop' | 'slurm' | 'local_run' | string;
  session_id?: string | null;
  study_id?: string | null;
  job_id?: string | null;
  cluster?: string | null;
  started_at?: string;
  updated_at?: string;
}

export interface ChangeHistoryEntry {
  change_id: string;
  seq: number;
  timestamp: string;
  actor: string;
  actor_kind: 'agent' | 'researcher';
  action: string;
  summary: string;
  affected_nodes: string[];
  affected_titles: string[];
  node_actions: Record<string, 'added' | 'updated' | 'removed' | 'linked'>;
  reversible: boolean;
  reverted: boolean;
  seen: boolean;
}

export interface GraphData {
  nodes: GraphNode[];
  edges: GraphEdge[];
  total_nodes: number;
  total_edges: number;
  focus_id: string | null;
  depth: number;
  proposals: ProposalItem[];
  counts?: GraphCounts;
  active_work?: WorkActivityItem[];
  change_history?: ChangeHistoryEntry[];
  seen_change_seq?: number;
  unseen_agent_changes?: number;
}

export interface ClusterCard {
  name: string;
  display_name?: string;
  hostname?: string;
  running: number;
  pending: number;
  failed: number;
  total_jobs: number;
  auth_tripped: boolean;
  cooldown_s: number;
  last_error?: string;
}

export interface ClusterJob {
  job_id: string;
  cluster: string;
  name: string;
  state: string;
  partition?: string;
  elapsed?: string;
}

export interface ClusterStatusData {
  configured: boolean;
  clusters: ClusterCard[];
  jobs: ClusterJob[];
  any_tripped: boolean;
}

export interface StudySummary {
  study_id: string;
  title: string;
  scientific_intent: string;
  run_count: number;
  converged_count: number;
  failed_count: number;
  coverage_pct: number;
  overall_health: string;
  pinned: boolean;
  archived: boolean;
  constant_params?: Record<string, unknown>;
  varying_params?: Record<string, unknown[]>;
  headline_observable?: string | null;
  headline_observable_label?: string | null;
  headline_range: string | null;
  observable_labels?: Record<string, string>;
  parameter_labels?: Record<string, string>;
  representative_figure?: string | null;
  representative_figure_url?: string | null;
  figures?: string[];
  figure_items?: FigurePreviewItem[];
  hdf5_datasets?: string[];
  hdf5_files?: H5FileEntry[];
  varying_summary?: string[];
  thumbnail_data_uri: string | null;
  claim_ids?: string[];
  updated_at?: string | null;
}

export interface HeatmapSpec {
  metric: string;
  metric_label?: string;
  x_label: string;
  x_display_label?: string;
  y_label: string;
  y_display_label?: string;
  x_values: number[];
  y_values: number[];
  grid: (number | null)[][];
  health_grid?: (string | null)[][];
  z_min: number;
  z_max: number;
}

export interface StepperStep {
  value: number;
  label: string;
  run_count: number;
  run_ids?: string[];
  figure: string | null;
  figure_data_uri: string | null;
  figure_full_url?: string | null;
  observables: Record<string, number>;
}

export interface StepperAxis {
  axis: string;
  axis_label?: string;
  steps: StepperStep[];
}

export interface GalleryItem {
  path: string;
  name: string;
  run_count: number;
  data_uri: string | null;
  full_url?: string | null;
  vscode_uri?: string | null;
}

export interface H5Target {
  spec: string;
  file: string;
  dataset: string;
  name: string;
  vscode_uri?: string | null;
}

export interface H5FileEntry {
  path: string;
  name?: string;
  datasets: string[];
  vscode_uri?: string | null;
}

export interface StudyRunRow {
  run_id: string;
  name: string;
  status: string;
  health: string;
  pinned: boolean;
  figures?: string[];
  hdf5_datasets?: string[];
  params: Record<string, unknown>;
  numerical: Record<string, unknown>;
  observables: Record<string, unknown>;
}

export interface StudyDetail extends StudySummary {
  constant_params: Record<string, unknown>;
  varying_params: Record<string, unknown[]>;
  changed_columns: {
    physical: string[];
    numerical: string[];
    observables: string[];
  };
  runs: StudyRunRow[];
  heatmaps: HeatmapSpec[];
  stepper_axes: StepperAxis[];
  gallery: GalleryItem[];
  h5web_targets?: H5Target[];
  hdf5_files?: H5FileEntry[];
}

export interface FocusRequest {
  readonly id: string;
  readonly seq: number;
}

export interface HostNavigateEvent {
  view: WorkbenchTab;
  focusId?: string | null;
  studyId?: string | null;
  refresh?: boolean;
}

export interface OpenFileOptions {
  lineEnd?: number | null;
  anchor?: string | null;
}

export interface WorkbenchTransport {
  readonly kind: 'vscode' | 'http';
  call<T = unknown>(method: string, params?: Record<string, unknown>): Promise<T>;
  openFile(relPath: string, line?: number, opts?: OpenFileOptions): Promise<void>;
  openView?(view: WorkbenchTab, opts?: { focusId?: string; studyId?: string }): Promise<void>;
  copyText(text: string): Promise<boolean>;
  resolveImageUrl(relPath?: string | null, preferredUrl?: string | null, dataUri?: string | null): string | null;
  resolveCardPreviewUrl(
    relPath?: string | null,
    previewUrl?: string | null,
    preferredUrl?: string | null,
    dataUri?: string | null,
    naturalWidth?: number | null,
  ): string | null;
  onThemeChange?(cb: (theme: ThemeMode) => void): () => void;
  onRefresh?(cb: () => void): () => void;
  onNavigate?(cb: (ev: HostNavigateEvent) => void): () => void;
}
