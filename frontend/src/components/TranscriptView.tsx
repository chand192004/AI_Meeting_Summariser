import React, { useEffect, useState } from 'react';
import { AlertCircle, CheckCircle2, Clock3, Download, FileText, RefreshCw, Users } from 'lucide-react';
import api, { buildApiUrl } from '../api';
import { VideoData } from '../types';

interface TranscriptViewProps {
  video: VideoData;
  onVideoUpdated: (updatedVideo: VideoData) => void;
}

const TranscriptView: React.FC<TranscriptViewProps> = ({ video, onVideoUpdated }) => {
  const [activeTab, setActiveTab] = useState<'overview' | 'file' | 'summary'>('overview');
  const [refreshing, setRefreshing] = useState(false);

  useEffect(() => {
    if (video.status !== 'completed') {
      const interval = window.setInterval(async () => {
        try {
          const response = await api.get(`/video-status/${video.video_id}`);
          onVideoUpdated(response.data);

          if (response.data.status === 'completed') {
            window.clearInterval(interval);
          }
        } catch (error) {
          console.error('Error refreshing status:', error);
        }
      }, 3000);

      return () => window.clearInterval(interval);
    }
    return undefined;
  }, [video.video_id, video.status, onVideoUpdated]);

  const handleRefresh = async () => {
    setRefreshing(true);
    try {
      const response = await api.get(`/video-status/${video.video_id}`);
      onVideoUpdated(response.data);
    } catch (error) {
      console.error('Error refreshing data:', error);
    } finally {
      setRefreshing(false);
    }
  };

  const downloadTranscript = () => {
    const transcriptPath = video.transcript_download_url || `/video/${video.video_id}/transcript`;
    const link = document.createElement('a');
    link.href = buildApiUrl(transcriptPath);
    link.download = video.transcript_filename || `${video.original_filename}_transcript.txt`;
    link.rel = 'noopener';
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  if (video.status !== 'completed') {
    const isError = video.status.startsWith('error');

    return (
      <div className="mx-auto max-w-5xl rounded-lg border border-slate-200 bg-white p-6">
        <div className="flex items-center justify-between">
          <h2 className="text-xl font-semibold">{video.original_filename}</h2>
          <button
            onClick={handleRefresh}
            disabled={refreshing}
            className="rounded-md p-2 text-slate-600 hover:bg-slate-100 disabled:opacity-50"
          >
            <RefreshCw className={`h-4 w-4 ${refreshing ? 'animate-spin' : ''}`} />
          </button>
        </div>

        <div className="py-14 text-center">
          {isError ? (
            <AlertCircle className="mx-auto mb-4 h-14 w-14 text-rose-500" />
          ) : (
            <div className="mx-auto mb-4 h-14 w-14 rounded-full border-4 border-slate-900 border-t-transparent animate-spin" />
          )}
          <h3 className="text-lg font-semibold">{isError ? 'Processing failed' : 'Preparing the transcript file'}</h3>
          <p className="mt-2 text-sm text-slate-600">
            Status: {video.status} ({video.progress}%)
          </p>
          {!isError && (
            <>
              <div className="mx-auto mt-5 h-2 w-full max-w-md rounded-full bg-slate-200">
                <div className="h-2 rounded-full bg-slate-900 transition-all" style={{ width: `${video.progress}%` }} />
              </div>
              <p className="mt-4 text-sm text-slate-600">
                We&apos;re generating the transcript file, summary, and question-answering context for this meeting.
              </p>
            </>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <section className="rounded-lg border border-slate-200 bg-white p-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div>
            <h2 className="text-2xl font-semibold">{video.original_filename}</h2>
            <p className="mt-2 text-sm text-slate-600">
              Completed {video.updated_at ? new Date(video.updated_at).toLocaleString() : 'just now'}
            </p>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={downloadTranscript}
              disabled={!video.transcript_ready}
              className="flex items-center gap-2 rounded-md border border-slate-200 px-3 py-2 text-sm hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Download className="h-4 w-4" />
              Download transcript file
            </button>
            <button
              onClick={handleRefresh}
              disabled={refreshing}
              className="rounded-md p-2 text-slate-600 hover:bg-slate-100 disabled:opacity-50"
            >
              <RefreshCw className={`h-4 w-4 ${refreshing ? 'animate-spin' : ''}`} />
            </button>
          </div>
        </div>

        {video.insights && (
          <div className="mt-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <div className="rounded-md bg-slate-50 p-4">
              <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Duration</p>
              <p className="mt-2 text-lg font-semibold">{video.insights.duration_label}</p>
            </div>
            <div className="rounded-md bg-slate-50 p-4">
              <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Speakers</p>
              <p className="mt-2 text-lg font-semibold">{video.insights.speaker_count}</p>
            </div>
            <div className="rounded-md bg-slate-50 p-4">
              <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Transcript segments</p>
              <p className="mt-2 text-lg font-semibold">{video.insights.segment_count}</p>
            </div>
            <div className="rounded-md bg-slate-50 p-4">
              <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Words</p>
              <p className="mt-2 text-lg font-semibold">{video.insights.word_count}</p>
            </div>
          </div>
        )}

        <div className="mt-6 flex flex-wrap gap-2">
          {[
            { id: 'overview', label: 'Overview', icon: Users },
            { id: 'file', label: 'Transcript File', icon: FileText },
            { id: 'summary', label: 'Summary', icon: Clock3 },
          ].map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              onClick={() => setActiveTab(id as 'overview' | 'file' | 'summary')}
              className={`flex items-center gap-2 rounded-md px-4 py-2 text-sm font-medium ${
                activeTab === id ? 'bg-slate-900 text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
              }`}
            >
              <Icon className="h-4 w-4" />
              {label}
            </button>
          ))}
        </div>
      </section>

      {activeTab === 'overview' && (
        <section className="grid gap-6 lg:grid-cols-[minmax(0,1.25fr)_360px]">
          <div className="rounded-lg border border-slate-200 bg-white p-6">
            <h3 className="text-lg font-semibold">Meeting snapshot</h3>
            <div className="mt-4 space-y-4">
              {video.insights?.summary_preview?.length ? (
                video.insights.summary_preview.map((line, index) => (
                  <div key={index} className="rounded-md bg-slate-50 p-4 text-sm leading-6 text-slate-700">
                    {line}
                  </div>
                ))
              ) : (
                <p className="text-sm text-slate-600">No high-level summary points are available yet.</p>
              )}
            </div>
          </div>

          <div className="space-y-6">
            <section className="rounded-lg border border-slate-200 bg-white p-6">
              <h3 className="text-lg font-semibold">Transcript file status</h3>
              <div className="mt-4 rounded-md bg-slate-50 p-4">
                <div className="flex items-start gap-3">
                  <CheckCircle2 className={`mt-0.5 h-5 w-5 ${video.transcript_ready ? 'text-emerald-600' : 'text-slate-400'}`} />
                  <div>
                    <p className="text-sm font-medium text-slate-900">
                      {video.transcript_ready ? 'Transcript file is ready' : 'Transcript file is not ready yet'}
                    </p>
                    <p className="mt-1 text-sm text-slate-600">
                      {video.transcript_ready
                        ? 'Download the generated text file whenever you need the full meeting transcript.'
                        : 'Refresh the meeting in a moment and the download button should appear once processing finishes.'}
                    </p>
                  </div>
                </div>
              </div>
            </section>

            <section className="rounded-lg border border-slate-200 bg-white p-6">
              <h3 className="text-lg font-semibold">Speakers</h3>
              <div className="mt-4 flex flex-wrap gap-2">
                {video.insights?.speakers?.length ? video.insights.speakers.map((speaker) => (
                  <span key={speaker} className="rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700">
                    {speaker}
                  </span>
                )) : (
                  <p className="text-sm text-slate-600">No speaker labels available.</p>
                )}
              </div>
            </section>
          </div>
        </section>
      )}

      {activeTab === 'file' && (
        <section className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
          <div className="rounded-lg border border-slate-200 bg-white p-6">
            <div className="flex items-start gap-4">
              <div className="rounded-lg bg-slate-100 p-3">
                <FileText className="h-6 w-6 text-slate-700" />
              </div>
              <div className="min-w-0 flex-1">
                <h3 className="text-lg font-semibold">Download the meeting transcript</h3>
                <p className="mt-2 text-sm leading-6 text-slate-600">
                  We now keep the transcript as a generated text file instead of rendering the full meeting text in the interface.
                  That makes it easier to save, share, and review offline.
                </p>

                <div className="mt-5 rounded-md bg-slate-50 p-4 text-sm text-slate-700">
                  <p><span className="font-medium text-slate-900">File name:</span> {video.transcript_filename || 'Transcript will appear here once ready'}</p>
                  <p className="mt-2"><span className="font-medium text-slate-900">Includes:</span> speaker labels, timestamps, and the full meeting transcript text.</p>
                </div>

                <div className="mt-5">
                  <button
                    onClick={downloadTranscript}
                    disabled={!video.transcript_ready}
                    className="inline-flex items-center gap-2 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    <Download className="h-4 w-4" />
                    {video.transcript_ready ? 'Download .txt transcript' : 'Transcript file is still preparing'}
                  </button>
                </div>
              </div>
            </div>
          </div>

          <aside className="rounded-lg border border-slate-200 bg-white p-6">
            <h3 className="text-lg font-semibold">What to use in the app</h3>
            <div className="mt-4 space-y-3 text-sm text-slate-600">
              <p>Use the summary for a quick read before opening the file.</p>
              <p>Use the assistant tab when you want specific answers grounded in the meeting.</p>
              <p>Use the downloaded transcript when you need exact wording or a shareable artifact.</p>
            </div>
          </aside>
        </section>
      )}

      {activeTab === 'summary' && (
        <section className="rounded-lg border border-slate-200 bg-white p-6">
          {video.summary ? (
            <div className="space-y-4 whitespace-pre-wrap text-sm leading-7 text-slate-800">
              {video.summary.split('\n\n').map((block, index) => (
                <div key={index} className="rounded-md bg-slate-50 p-4">{block}</div>
              ))}
            </div>
          ) : (
            <div className="py-12 text-center">
              <AlertCircle className="mx-auto mb-4 h-12 w-12 text-slate-400" />
              <p className="text-sm text-slate-600">No summary is available for this meeting.</p>
            </div>
          )}
        </section>
      )}
    </div>
  );
};

export default TranscriptView;
