export type WorkbenchTab = 'knowledge' | 'compute';
export type RefreshScope = 'full' | 'progress';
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
  file?: string | null;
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
  stale_claims?: string[];
  stale_reason?: string;
  unified_diff: string;
}

export interface WorkActivityProgress {
  pct?: number | null;
  current?: number | null;
  total?: number | null;
  stage?: string;
  elapsed_s?: number | null;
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
  progress?: WorkActivityProgress | null;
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

export interface RunProgress {
  state: string;
  completed?: number | null;
  total?: number | null;
  pct?: number | null;
  stage?: string;
  elapsed_seconds?: number | null;
  pid?: number | null;
  exit_code?: number | null;
  started_at?: string | null;
  updated_at?: string | null;
}

export interface StudyProgressEntry {
  run_count: number;
  planned_count: number;
  running_count: number;
  live_progress: RunProgress | null;
}

export interface StudiesProgressPayload {
  studies: Record<string, StudyProgressEntry>;
  has_active_runs: boolean;
}

export interface StudySummary {
  study_id: string;
  title: string;
  scientific_intent: string;
  run_count: number;
  planned_count?: number;
  running_count?: number;
  converged_count: number;
  passed_count?: number;
  unchecked_count?: number;
  warned_count?: number;
  successful_count?: number;
  failed_count: number;
  superseded_failed_count?: number;
  coverage_pct: number;
  overall_health: string;
  live_progress?: RunProgress | null;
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
  progress?: RunProgress | null;
  figures?: string[];
  hdf5_datasets?: string[];
  params: Record<string, unknown>;
  numerical: Record<string, unknown>;
  observables: Record<string, unknown>;
  all_params?: Record<string, unknown>;
  all_numerical?: Record<string, unknown>;
  all_observables?: Record<string, unknown>;
  health_checks?: ToleranceCheck[];
  coverage?: RegimeCoverage | null;
  claim_ids?: string[];
  source_files?: string[];
  data_files?: string[];
  tags?: string[];
  scientific_intent?: string;
  host?: string | null;
  started_at?: string | null;
  runtime_seconds?: number | null;
  logic_hash?: string | null;
}

export type ComplexMode = 'magnitude' | 'phase' | 'real' | 'imag' | 'both';
export type AxisScale = 'linear' | 'log';
export type DataFileFormat = 'hdf5' | 'npz' | 'npy' | 'csv' | 'json';

export interface ToleranceCheck {
  name: string;
  value?: number | null;
  tolerance?: number | null;
  status: string;
  detail?: string;
}

export interface RegimeCoverage {
  total_points: number;
  converged_points: number;
  failed_points: number;
  oom_points: number;
  unconverged_reason?: string;
}

export interface StudyAxisInfo {
  key: string;
  clean_key: string;
  source: 'physical' | 'numerical';
  label: string;
  is_numeric: boolean;
  values: Array<number | string | boolean>;
}

export interface DataFileRef {
  path: string;
  name: string;
  format: DataFileFormat;
  datasets: string[];
  vscode_uri?: string | null;
  entries?: DataEntryInfo[];
  root_attrs?: Record<string, unknown>;
}

export interface DataEntryInfo {
  path: string;
  shape: number[];
  dtype: string;
  nbytes: number;
  is_complex: boolean;
  ndim: number;
  kind: 'array' | 'table' | 'scalar' | 'json';
  columns: string[];
  attrs: Record<string, unknown>;
  axis_labels?: string[];
  axis_names?: string[];
  coords_inferred?: boolean;
  is_coordinate?: boolean;
}

export interface DataFileInspection {
  file_path: string;
  name: string;
  format: DataFileFormat;
  size_bytes: number;
  entries: DataEntryInfo[];
  root_attrs?: Record<string, unknown>;
  error?: string | null;
}

export interface DatasetSlicePayload {
  file_path: string;
  dataset_path: string;
  format: string;
  selection: string;
  shape: number[];
  sliced_shape: number[];
  dtype: string;
  is_complex: boolean;
  complex_mode: ComplexMode;
  has_nan: boolean;
  has_inf: boolean;
  min_value?: number | null;
  max_value?: number | null;
  mean_value?: number | null;
  truncated: boolean;
  downsampled: boolean;
  view_kind: 'scalar' | '1d' | '2d' | 'table' | 'json';
  values_1d: Array<number | null>;
  coords_1d: number[];
  grid_2d: Array<Array<number | null>>;
  x_coords_2d: number[];
  y_coords_2d: number[];
  transposed?: boolean;
  axis_labels?: string[];
  axis_names?: string[];
  full_axis_labels?: string[];
  full_axis_names?: string[];
  coords_inferred?: boolean;
  table_columns: string[];
  table_rows: Array<Record<string, unknown>>;
  scalar_value?: unknown;
  attrs: Record<string, unknown>;
  root_attrs?: Record<string, unknown>;
}

export interface ReferenceLineSpec {
  axis: 'x' | 'y';
  value: number;
  label?: string;
  style?: 'dashed' | 'solid';
}

export interface Hdf5SeriesSource {
  path: string;
  dataset: string;
  x_dataset?: string | null;
  y_dataset?: string | null;
  selection?: string;
  slice_axes?: number[];
  slice_axis_labels?: Record<string, string[]>;
  label?: string | null;
  complex_mode?: ComplexMode;
  mode?: 'line' | 'scatter' | 'both';
  reference_lines?: ReferenceLineSpec[];
}

export interface InlineSeriesSpec {
  label: string;
  x: Array<number | string>;
  y: Array<number | null>;
  y_err?: Array<number | null> | null;
  mode?: 'line' | 'scatter' | 'both';
}

export interface StudyViewSpec {
  id: string;
  title: string;
  description?: string;
  study_match?: string | null;
  kind: 'curve' | 'scatter' | 'heatmap' | 'table' | 'comparison' | 'series_data';
  data_source?: Hdf5SeriesSource | null;
  series_sources?: Hdf5SeriesSource[];
  x?: string | null;
  y?: string[];
  z?: string | null;
  color_by?: string | null;
  slice_fixed?: Record<string, unknown>;
  x_scale?: AxisScale;
  y_scale?: AxisScale;
  z_scale?: AxisScale;
  reference_lines?: ReferenceLineSpec[];
  columns?: string[];
  series?: InlineSeriesSpec[];
  grid?: Array<Array<number | null>>;
  x_values?: number[];
  y_values?: number[];
  x_label?: string | null;
  y_label?: string | null;
  z_label?: string | null;
  source_path?: string | null;
}

export interface InspectorParamSpec {
  name: string;
  label?: string;
  kind: 'number' | 'slider' | 'select' | 'text' | 'boolean';
  default?: unknown;
  min?: number | null;
  max?: number | null;
  step?: number | null;
  options?: unknown[];
}

export interface StudyInspectorSpec {
  id: string;
  name: string;
  path: string;
  kind: 'python' | 'marimo';
  description?: string;
  study_match?: string | null;
  params: InspectorParamSpec[];
}

export interface InspectorCard {
  kind: 'markdown' | 'metrics' | 'table' | 'curve' | 'heatmap' | 'figure';
  title?: string;
  markdown?: string;
  metrics?: Record<string, unknown>;
  columns?: string[];
  rows?: Array<Record<string, unknown>>;
  series?: InlineSeriesSpec[];
  x_label?: string;
  y_label?: string;
  x_scale?: AxisScale;
  y_scale?: AxisScale;
  reference_lines?: ReferenceLineSpec[];
  grid?: Array<Array<number | null>>;
  x_values?: number[];
  y_values?: number[];
  z_label?: string;
  z_scale?: AxisScale;
  figure_path?: string | null;
  figure_url?: string | null;
  figure_data_uri?: string | null;
  caption?: string;
}

export interface InspectorRunResult {
  ok: boolean;
  inspector_id: string;
  title?: string;
  cards: InspectorCard[];
  error?: string | null;
  stderr_excerpt?: string;
  duration_ms?: number;
}

export interface StudyComparisonMetricDelta {
  a: unknown;
  b: unknown;
  delta?: number | null;
  abs_diff?: number | null;
  rel_diff?: number | null;
  equal?: boolean;
}

export interface StudyComparisonMatchRow {
  physical_point: Record<string, unknown>;
  run_a_id: string;
  run_b_id: string;
  logic_hash_same: boolean;
  numerical_diff: Record<string, { a: unknown; b: unknown }>;
  observable_deltas: Record<string, StudyComparisonMetricDelta>;
}

export interface StudyComparisonResult {
  mode: 'slice' | 'studies' | string;
  label_a: string;
  label_b: string;
  match_keys: string[];
  match_key_labels?: Record<string, string>;
  observable_labels?: Record<string, string>;
  matched: StudyComparisonMatchRow[];
  ambiguous?: { physical_point: Record<string, unknown>; run_a_ids: string[]; run_b_ids: string[] }[];
  only_in_a: string[];
  only_in_b: string[];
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
  all_axes?: StudyAxisInfo[];
  data_files?: DataFileRef[];
  custom_views?: StudyViewSpec[];
  custom_view_warnings?: Array<{ path: string; error: string }>;
  inspectors?: StudyInspectorSpec[];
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
  /** 'split' opens beside the current panel; 'window' opens a small floating/auxiliary window. */
  target?: 'split' | 'window';
  /** Natural image dimensions (px) used to size a floating figure window. */
  width?: number | null;
  height?: number | null;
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
  onRefresh?(cb: (scope?: RefreshScope) => void): () => void;
  onNavigate?(cb: (ev: HostNavigateEvent) => void): () => void;
}
