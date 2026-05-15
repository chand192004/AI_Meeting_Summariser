import React, { useMemo, useState } from 'react';
import { Calendar, CheckCircle, Clock3, Eye, FileVideo, Search, Trash2, AlertTriangle } from 'lucide-react';
import api from '../api';
import { LibrarySummary, Video } from '../types';

interface VideoListProps {
  videos: Video[];
  summary: LibrarySummary;
  onVideoSelected: (video: Video) => void;
  onVideoDeleted: () => void;
}

const VideoList: React.FC<VideoListProps> = ({ videos, summary, onVideoSelected, onVideoDeleted }) => {
  const [deleting, setDeleting] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | 'completed' | 'processing' | 'error'>('all');

  const filteredVideos = useMemo(() => {
    return [...videos]
      .sort((a, b) => new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime())
      .filter((video) => {
        const matchesSearch = video.original_filename.toLowerCase().includes(search.toLowerCase());
        const normalizedStatus = video.status.startsWith('error')
          ? 'error'
          : video.status === 'completed'
            ? 'completed'
            : video.status === 'uploaded'
              ? 'processing'
              : 'processing';
        const matchesStatus = statusFilter === 'all' || normalizedStatus === statusFilter;
        return matchesSearch && matchesStatus;
      });
  }, [videos, search, statusFilter]);

  const handleDelete = async (videoId: string) => {
    if (!window.confirm('Delete this meeting and all associated transcript data?')) {
      return;
    }

    setDeleting(videoId);
    try {
      await api.delete(`/video/${videoId}`);
      onVideoDeleted();
    } catch (error) {
      console.error('Error deleting video:', error);
      alert('Failed to delete video');
    } finally {
      setDeleting(null);
    }
  };

  const getStatusMeta = (status: string) => {
    if (status.startsWith('error')) {
      return {
        label: 'Needs attention',
        icon: <AlertTriangle className="h-4 w-4 text-rose-600" />,
        tone: 'bg-rose-100 text-rose-700',
      };
    }
    if (status === 'completed') {
      return {
        label: 'Ready',
        icon: <CheckCircle className="h-4 w-4 text-emerald-600" />,
        tone: 'bg-emerald-100 text-emerald-700',
      };
    }
    return {
      label: 'Processing',
      icon: <Clock3 className="h-4 w-4 text-amber-600" />,
      tone: 'bg-amber-100 text-amber-700',
    };
  };

  const formatDate = (dateString: string) =>
    new Date(dateString).toLocaleString([], {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });

  if (videos.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-slate-300 bg-white px-6 py-16 text-center">
        <FileVideo className="mx-auto mb-4 h-16 w-16 text-slate-400" />
        <h3 className="text-lg font-semibold text-slate-900">No meetings yet</h3>
        <p className="mt-2 text-sm text-slate-600">Upload a recording to build your transcript library.</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <section className="rounded-lg border border-slate-200 bg-white p-5">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <h2 className="text-xl font-semibold">Meeting library</h2>
            <p className="mt-1 text-sm text-slate-600">Search, filter, and reopen processed recordings quickly.</p>
          </div>
          <div className="flex flex-wrap gap-2 text-sm">
            <span className="rounded-md bg-slate-100 px-3 py-2">{summary.total} total</span>
            <span className="rounded-md bg-emerald-100 px-3 py-2 text-emerald-700">{summary.completed} ready</span>
            <span className="rounded-md bg-amber-100 px-3 py-2 text-amber-700">{summary.processing} processing</span>
            <span className="rounded-md bg-rose-100 px-3 py-2 text-rose-700">{summary.failed} failed</span>
          </div>
        </div>

        <div className="mt-5 grid gap-3 lg:grid-cols-[minmax(0,1fr)_220px]">
          <label className="flex items-center gap-3 rounded-md border border-slate-200 bg-slate-50 px-3 py-2">
            <Search className="h-4 w-4 text-slate-400" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search by file name"
              className="w-full border-0 bg-transparent text-sm outline-none"
            />
          </label>

          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as 'all' | 'completed' | 'processing' | 'error')}
            className="rounded-md border border-slate-200 bg-white px-3 py-2 text-sm outline-none"
          >
            <option value="all">All statuses</option>
            <option value="completed">Ready</option>
            <option value="processing">Processing</option>
            <option value="error">Needs attention</option>
          </select>
        </div>
      </section>

      <div className="grid gap-4">
        {filteredVideos.map((video) => {
          const statusMeta = getStatusMeta(video.status);
          return (
            <section key={video.video_id} className="rounded-lg border border-slate-200 bg-white p-5">
              <div className="flex flex-col gap-5 lg:flex-row lg:items-start lg:justify-between">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-3">
                    <div className="rounded-md bg-slate-100 p-2">
                      <FileVideo className="h-5 w-5 text-slate-600" />
                    </div>
                    <h3 className="truncate text-lg font-semibold">{video.original_filename}</h3>
                    <span className={`inline-flex items-center gap-2 rounded-full px-3 py-1 text-xs font-medium ${statusMeta.tone}`}>
                      {statusMeta.icon}
                      {statusMeta.label}
                    </span>
                  </div>

                  <div className="mt-4 flex flex-wrap gap-5 text-sm text-slate-600">
                    <span className="flex items-center gap-2">
                      <Calendar className="h-4 w-4" />
                      Added {formatDate(video.created_at)}
                    </span>
                    <span className="flex items-center gap-2">
                      <Clock3 className="h-4 w-4" />
                      Updated {formatDate(video.updated_at)}
                    </span>
                  </div>

                  {video.status !== 'completed' && !video.status.startsWith('error') && (
                    <div className="mt-4 max-w-xl">
                      <div className="mb-2 flex items-center justify-between text-sm text-slate-600">
                        <span>{video.status.replace(/_/g, ' ')}</span>
                        <span>{video.progress}%</span>
                      </div>
                      <div className="h-2 rounded-full bg-slate-200">
                        <div
                          className="h-2 rounded-full bg-slate-900 transition-all"
                          style={{ width: `${video.progress}%` }}
                        />
                      </div>
                    </div>
                  )}

                  {video.status.startsWith('error') && (
                    <div className="mt-4 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">
                      {video.status}
                    </div>
                  )}
                </div>

                <div className="flex items-center gap-2">
                  {video.status === 'completed' && (
                    <button
                      onClick={() => onVideoSelected(video)}
                      className="flex items-center gap-2 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
                    >
                      <Eye className="h-4 w-4" />
                      Open
                    </button>
                  )}
                  <button
                    onClick={() => handleDelete(video.video_id)}
                    disabled={deleting === video.video_id}
                    className="rounded-md border border-rose-200 px-3 py-2 text-rose-700 hover:bg-rose-50 disabled:opacity-50"
                    title="Delete meeting"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            </section>
          );
        })}
      </div>
    </div>
  );
};

export default VideoList;
