import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { systemApi } from '../api/client';

interface JobRun {
  job: string;
  started: string;
  finished: string | null;
  status: string;
  duration_ms: number | null;
  detail: string;
}

interface JobSummary {
  id: string;
  name: string;
  trigger: string;
  next_run: string | null;
  last_run: JobRun | null;
  total_runs: number;
  success_count: number;
  error_count: number;
}

interface JobsData {
  jobs: JobSummary[];
  history: JobRun[];
}

function timeAgo(dateStr: string): string {
  const seconds = Math.floor((Date.now() - new Date(dateStr).getTime()) / 1000);
  if (seconds < 0) return `in ${Math.abs(seconds)}s`;
  if (seconds < 60) return 'just now';
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}

function timeUntil(dateStr: string): string {
  const seconds = Math.floor((new Date(dateStr).getTime() - Date.now()) / 1000);
  if (seconds < 0) return 'overdue';
  if (seconds < 60) return `${seconds}s`;
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m`;
  const hours = Math.floor(minutes / 60);
  return `${hours}h ${minutes % 60}m`;
}

function formatDuration(ms: number | null): string {
  if (ms === null) return '—';
  if (ms < 1000) return `${ms}ms`;
  if (ms < 60000) return `${(ms / 1000).toFixed(1)}s`;
  return `${(ms / 60000).toFixed(1)}m`;
}

const statusStyle: Record<string, { color: string; bg: string }> = {
  success: { color: 'var(--accent-green)', bg: 'rgba(16,185,129,0.1)' },
  error: { color: 'var(--accent-red)', bg: 'rgba(239,68,68,0.1)' },
  running: { color: 'var(--accent-amber)', bg: 'rgba(245,158,11,0.1)' },
};

export function Jobs() {
  const [selectedJob, setSelectedJob] = useState<string | null>(null);
  const { data, isLoading } = useQuery<JobsData>({
    queryKey: ['jobs'],
    queryFn: () => systemApi.jobs(),
    refetchInterval: 10_000,
  });

  if (isLoading) {
    return (
      <div className="space-y-5 fade-in">
        <h1 className="text-xl font-bold">Jobs</h1>
        <div className="card p-6 h-64 animate-pulse" style={{ background: 'var(--bg-card)' }} />
      </div>
    );
  }

  if (!data) return null;

  const filteredHistory = selectedJob
    ? data.history.filter((h) => h.job === selectedJob || h.job.includes(selectedJob) || selectedJob.includes(h.job))
    : data.history;

  return (
    <div className="space-y-5 fade-in">
      <div>
        <h1 className="text-xl font-bold">Scheduled Jobs</h1>
        <p className="text-xs mt-1" style={{ color: 'var(--text-muted)' }}>
          Monitor all background jobs — scraping, analysis, recommendations, consolidation.
        </p>
      </div>

      {/* Job Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
        {data.jobs.map((job) => {
          const lastStatus = job.last_run?.status ?? 'none';
          const ss = statusStyle[lastStatus] ?? { color: 'var(--text-muted)', bg: 'var(--bg-surface)' };
          const isSelected = selectedJob === job.id;

          return (
            <button
              key={job.id}
              onClick={() => setSelectedJob(isSelected ? null : job.id)}
              className={`card p-4 text-left transition-all ${isSelected ? 'glow-indigo' : ''}`}
              style={{ background: 'var(--bg-card)' }}
            >
              <div className="flex items-center justify-between mb-2">
                <span className="text-sm font-semibold" style={{ color: 'var(--text-primary)' }}>{job.id}</span>
                <span className="text-[10px] px-1.5 py-0.5 rounded font-medium" style={{ color: ss.color, background: ss.bg }}>
                  {lastStatus}
                </span>
              </div>

              <div className="text-[10px] mono mb-2" style={{ color: 'var(--text-muted)' }}>
                {job.trigger}
              </div>

              <div className="grid grid-cols-2 gap-2 text-[10px]">
                <div>
                  <div style={{ color: 'var(--text-muted)' }}>Next run</div>
                  <div style={{ color: 'var(--accent-cyan)' }}>
                    {job.next_run ? (
                      <>
                        <span>{timeUntil(job.next_run)}</span>
                        <div className="text-[9px]" style={{ color: 'var(--text-muted)' }}>
                          {new Date(job.next_run).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })}
                        </div>
                      </>
                    ) : '—'}
                  </div>
                </div>
                <div>
                  <div style={{ color: 'var(--text-muted)' }}>Last run</div>
                  <div style={{ color: 'var(--text-secondary)' }}>
                    {job.last_run?.started ? timeAgo(job.last_run.started) : 'never'}
                  </div>
                </div>
                <div>
                  <div style={{ color: 'var(--text-muted)' }}>Duration</div>
                  <div style={{ color: 'var(--text-secondary)' }}>
                    {formatDuration(job.last_run?.duration_ms ?? null)}
                  </div>
                </div>
                <div>
                  <div style={{ color: 'var(--text-muted)' }}>Runs</div>
                  <div>
                    <span style={{ color: 'var(--accent-green)' }}>{job.success_count}</span>
                    {job.error_count > 0 && (
                      <span style={{ color: 'var(--accent-red)' }}> / {job.error_count} err</span>
                    )}
                  </div>
                </div>
              </div>
            </button>
          );
        })}
      </div>

      {/* Job History */}
      <div className="card p-5" style={{ background: 'var(--bg-card)' }}>
        <div className="flex items-center justify-between mb-3">
          <div className="label">
            {selectedJob ? `History: ${selectedJob}` : 'All Job History'}
          </div>
          {selectedJob && (
            <button onClick={() => setSelectedJob(null)} className="text-[10px]" style={{ color: 'var(--accent-indigo)' }}>
              Show all
            </button>
          )}
        </div>

        <div className="text-[10px] mono mb-3" style={{ color: 'var(--text-muted)' }}>
          {filteredHistory.length} runs
        </div>

        {filteredHistory.length > 0 ? (
          <div className="space-y-1.5 max-h-96 overflow-y-auto">
            {filteredHistory.map((run, i) => {
              const ss = statusStyle[run.status] ?? { color: 'var(--text-muted)', bg: 'var(--bg-surface)' };
              return (
                <div key={i} className="flex items-center gap-3 py-1.5 px-2 rounded"
                  style={{ background: i % 2 === 0 ? 'var(--bg-surface)' : 'transparent' }}>
                  <span className="text-[10px] px-1.5 py-0.5 rounded font-medium shrink-0" style={{ color: ss.color, background: ss.bg }}>
                    {run.status}
                  </span>
                  <span className="text-[10px] mono shrink-0" style={{ color: 'var(--text-secondary)' }}>
                    {run.job}
                  </span>
                  <span className="text-[10px] mono" style={{ color: 'var(--text-muted)' }}>
                    {run.started ? timeAgo(run.started) : '—'}
                  </span>
                  <span className="text-[10px] mono" style={{ color: 'var(--text-muted)' }}>
                    {formatDuration(run.duration_ms)}
                  </span>
                  {run.detail && (
                    <span className="text-[10px] truncate flex-1" style={{ color: 'var(--text-muted)' }}>
                      {run.detail}
                    </span>
                  )}
                </div>
              );
            })}
          </div>
        ) : (
          <p className="text-[10px]" style={{ color: 'var(--text-muted)' }}>No runs recorded yet.</p>
        )}
      </div>
    </div>
  );
}
