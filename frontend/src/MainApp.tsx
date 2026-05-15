import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Upload, FileText, MessageCircle, List, CheckCircle2, Clock3, AlertTriangle, Users } from 'lucide-react';
import VideoUpload from './components/VideoUpload';
import VideoList from './components/VideoList';
import TranscriptView from './components/TranscriptView';
import QAInterface from './components/QAInterface';
import api from './api';
import { LibrarySummary, Video, VideoData } from './types';

const emptyLibrarySummary: LibrarySummary = {
  total: 0,
  completed: 0,
  processing: 0,
  failed: 0,
};

const MainApp: React.FC = () => {
  const [activeTab, setActiveTab] = useState<'upload' | 'videos' | 'transcript' | 'qa'>('upload');
  const [selectedVideo, setSelectedVideo] = useState<VideoData | null>(null);
  const [videos, setVideos] = useState<Video[]>([]);
  const [librarySummary, setLibrarySummary] = useState<LibrarySummary>(emptyLibrarySummary);
  const [refreshKey, setRefreshKey] = useState(0);

  const fetchVideos = useCallback(async () => {
    try {
      const response = await api.get('/videos');
      setVideos(response.data.videos || []);
      setLibrarySummary(response.data.summary || emptyLibrarySummary);
    } catch (error) {
      console.error('Error fetching videos:', error);
    }
  }, []);

  useEffect(() => {
    void fetchVideos();
  }, [fetchVideos, refreshKey]);

  useEffect(() => {
    const interval = window.setInterval(() => {
      void fetchVideos();
    }, 4000);

    return () => window.clearInterval(interval);
  }, [fetchVideos]);

  useEffect(() => {
    if (!selectedVideo?.video_id) {
      return undefined;
    }

    const interval = window.setInterval(async () => {
      try {
        const response = await api.get(`/video-status/${selectedVideo.video_id}`);
        setSelectedVideo(response.data);
      } catch (error) {
        console.error('Error refreshing selected meeting:', error);
      }
    }, selectedVideo.status === 'completed' ? 12000 : 3000);

    return () => window.clearInterval(interval);
  }, [selectedVideo?.video_id, selectedVideo?.status]);

  const handleVideoUploaded = (videoData: VideoData) => {
    setSelectedVideo(videoData);
    setActiveTab('transcript');
    setRefreshKey((prev) => prev + 1);
  };

  const handleVideoSelected = async (video: Video) => {
    try {
      const response = await api.get(`/video-status/${video.video_id}`);
      setSelectedVideo(response.data);
    } catch (error) {
      console.error('Error fetching video result:', error);
      setSelectedVideo(video);
    } finally {
      setActiveTab('transcript');
    }
  };

  const overviewCards = useMemo(() => ([
    { label: 'Meetings', value: librarySummary.total, icon: List, tone: 'text-slate-700 bg-slate-100' },
    { label: 'Ready', value: librarySummary.completed, icon: CheckCircle2, tone: 'text-emerald-700 bg-emerald-100' },
    { label: 'Processing', value: librarySummary.processing, icon: Clock3, tone: 'text-amber-700 bg-amber-100' },
    { label: 'Needs attention', value: librarySummary.failed, icon: AlertTriangle, tone: 'text-rose-700 bg-rose-100' },
  ]), [librarySummary]);

  const tabs = [
    { id: 'upload' as const, label: 'Add Meeting', icon: Upload },
    { id: 'videos' as const, label: 'Library', icon: List },
    { id: 'transcript' as const, label: 'Transcript File', icon: FileText },
    { id: 'qa' as const, label: 'Assistant', icon: MessageCircle },
  ];

  return (
    <div className="min-h-screen bg-slate-100 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
          <div className="flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
            <div className="max-w-3xl">
              <p className="mb-2 text-sm font-medium text-blue-700">Academic meeting workspace</p>
              <h1 className="text-3xl font-semibold">AI Academic Assistant</h1>
              <p className="mt-2 text-sm leading-6 text-slate-600">
                Upload recordings, review long transcripts faster, and ask grounded questions with clearer answers.
              </p>
            </div>

            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {overviewCards.map((card) => {
                const Icon = card.icon;
                return (
                  <div key={card.label} className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-3">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-medium uppercase tracking-wide text-slate-500">{card.label}</span>
                      <span className={`rounded-md p-2 ${card.tone}`}>
                        <Icon className="h-4 w-4" />
                      </span>
                    </div>
                    <p className="mt-3 text-2xl font-semibold">{card.value}</p>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="mt-6 flex flex-wrap gap-2">
            {tabs.map((tab) => {
              const Icon = tab.icon;
              const isActive = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={`flex items-center gap-2 rounded-md px-4 py-2 text-sm font-medium transition-colors ${
                    isActive ? 'bg-slate-900 text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                  }`}
                >
                  <Icon className="h-4 w-4" />
                  {tab.label}
                </button>
              );
            })}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
        {selectedVideo && (
          <section className="mb-6 rounded-lg border border-slate-200 bg-white px-5 py-4">
            <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
              <div>
                <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Current meeting</p>
                <h2 className="mt-1 text-lg font-semibold">{selectedVideo.original_filename}</h2>
                <p className="mt-1 text-sm text-slate-600">
                  Status: <span className="font-medium text-slate-800">{selectedVideo.status}</span>
                  {selectedVideo.insights ? (
                    <span>
                      {' '}• {selectedVideo.insights.duration_label} • {selectedVideo.insights.speaker_count} speakers
                    </span>
                  ) : null}
                </p>
              </div>

              {selectedVideo.insights && (
                <div className="flex flex-wrap gap-2 text-sm text-slate-600">
                  <span className="rounded-md bg-slate-100 px-3 py-2">{selectedVideo.insights.segment_count} segments</span>
                  <span className="rounded-md bg-slate-100 px-3 py-2">{selectedVideo.insights.word_count} words</span>
                  <span className="rounded-md bg-slate-100 px-3 py-2 flex items-center gap-2">
                    <Users className="h-4 w-4" />
                    {selectedVideo.insights.speakers.slice(0, 3).join(', ')}
                  </span>
                </div>
              )}
            </div>
          </section>
        )}

        {activeTab === 'upload' && (
          <VideoUpload
            onVideoUploaded={handleVideoUploaded}
            onProcessingStarted={() => setRefreshKey((prev) => prev + 1)}
          />
        )}

        {activeTab === 'videos' && (
          <VideoList
            videos={videos}
            summary={librarySummary}
            onVideoSelected={handleVideoSelected}
            onVideoDeleted={() => setRefreshKey((prev) => prev + 1)}
          />
        )}

        {activeTab === 'transcript' && selectedVideo && (
          <TranscriptView
            video={selectedVideo}
            onVideoUpdated={(updatedVideo) => setSelectedVideo(updatedVideo)}
          />
        )}

        {activeTab === 'qa' && selectedVideo && (
          <QAInterface video={selectedVideo} />
        )}

        {activeTab === 'transcript' && !selectedVideo && (
          <div className="rounded-lg border border-dashed border-slate-300 bg-white px-6 py-16 text-center">
            <FileText className="mx-auto mb-4 h-14 w-14 text-slate-400" />
            <h3 className="text-lg font-semibold">Select a meeting to download its transcript file</h3>
            <p className="mt-2 text-sm text-slate-600">Pick one from the library or upload a new recording.</p>
            <button
              onClick={() => setActiveTab('videos')}
              className="mt-5 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
            >
              Open library
            </button>
          </div>
        )}

        {activeTab === 'qa' && !selectedVideo && (
          <div className="rounded-lg border border-dashed border-slate-300 bg-white px-6 py-16 text-center">
            <MessageCircle className="mx-auto mb-4 h-14 w-14 text-slate-400" />
            <h3 className="text-lg font-semibold">Choose a meeting before asking questions</h3>
            <p className="mt-2 text-sm text-slate-600">The assistant works best when it is anchored to a specific transcript.</p>
            <button
              onClick={() => setActiveTab('videos')}
              className="mt-5 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
            >
              Browse meetings
            </button>
          </div>
        )}
      </main>
    </div>
  );
};

export default MainApp;
