import React, { useState } from 'react';
import { AlertCircle, CheckCircle, FileVideo, Sparkles, Upload } from 'lucide-react';
import api from '../api';
import { VideoData } from '../types';

interface VideoUploadProps {
  onVideoUploaded: (videoData: VideoData) => void;
  onProcessingStarted?: (videoId: string) => void;
}

const MAX_FILE_SIZE_MB = 500;

const VideoUpload: React.FC<VideoUploadProps> = ({ onVideoUploaded, onProcessingStarted }) => {
  const [dragActive, setDragActive] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [progress, setProgress] = useState(0);
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');
  const [videoId, setVideoId] = useState('');

  const handleDrag = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(e.type === 'dragenter' || e.type === 'dragover');
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);

    if (e.dataTransfer.files?.[0]) {
      void handleFile(e.dataTransfer.files[0]);
    }
  };

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    e.preventDefault();
    if (e.target.files?.[0]) {
      void handleFile(e.target.files[0]);
    }
  };

  const handleFile = async (file: File) => {
    if (!file.type.startsWith('video/')) {
      setError('Please upload a valid video file.');
      return;
    }

    if (file.size > MAX_FILE_SIZE_MB * 1024 * 1024) {
      setError(`Please keep files under ${MAX_FILE_SIZE_MB}MB for smoother processing.`);
      return;
    }

    setError('');
    setUploading(true);
    setProcessing(false);
    setProgress(5);
    setStatus('Uploading meeting recording');

    try {
      const formData = new FormData();
      formData.append('file', file);

      const uploadResponse = await api.post('/upload-video', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });

      const { video_id } = uploadResponse.data;
      setVideoId(video_id);
      onProcessingStarted?.(video_id);
      setUploading(false);
      setProcessing(true);
      setStatus('Starting processing pipeline');

      await api.post(`/process-video/${video_id}`);

      const pollStatus = async () => {
        try {
          const statusResponse = await api.get(`/video-status/${video_id}`);
          const { status: currentStatus, progress: currentProgress } = statusResponse.data;

          setProgress(currentProgress);
          setStatus(currentStatus);

          if (currentStatus === 'completed') {
            setProcessing(false);
            setStatus('completed');
            onVideoUploaded(statusResponse.data);
          } else if (currentStatus.startsWith('error')) {
            setProcessing(false);
            setError(`Processing failed: ${currentStatus}`);
          } else {
            window.setTimeout(() => {
              void pollStatus();
            }, 2000);
          }
        } catch (pollError) {
          console.error('Failed to check status', pollError);
          setProcessing(false);
          setError('We could not refresh the processing status. Please check the meeting library.');
        }
      };

      void pollStatus();
    } catch (uploadError) {
      console.error('Upload failed', uploadError);
      setUploading(false);
      setProcessing(false);
      setError('Upload failed. Please try again with a supported recording.');
    }
  };

  const getStatusMessage = (currentStatus: string) => {
    const statusMap: Record<string, string> = {
      extracting_audio: 'Extracting audio from the recording',
      transcribing: 'Transcribing speech into text',
      diarizing: 'Separating speaker turns',
      summarizing: 'Generating a meeting summary',
      creating_embeddings: 'Preparing the assistant search index',
      completed: 'Meeting is ready',
    };
    return statusMap[currentStatus] || currentStatus.replace(/_/g, ' ');
  };

  return (
    <div className="mx-auto grid max-w-6xl gap-6 lg:grid-cols-[minmax(0,1.2fr)_360px]">
      <section className="rounded-lg border border-slate-200 bg-white p-6">
        <div className="max-w-2xl">
          <p className="mb-2 text-sm font-medium text-blue-700">Upload and process</p>
          <h2 className="text-2xl font-semibold">Turn meeting recordings into usable notes</h2>
          <p className="mt-2 text-sm leading-6 text-slate-600">
            The assistant extracts audio, generates a downloadable transcript file with speaker turns, writes a summary, and prepares the Q&A workspace.
          </p>
        </div>

        {!uploading && !processing && (
          <div
            className={`relative mt-6 rounded-lg border-2 border-dashed p-10 text-center transition-colors ${
              dragActive ? 'border-slate-900 bg-slate-50' : 'border-slate-300 hover:border-slate-400'
            }`}
            onDragEnter={handleDrag}
            onDragLeave={handleDrag}
            onDragOver={handleDrag}
            onDrop={handleDrop}
          >
            <input
              type="file"
              accept="video/*"
              onChange={handleChange}
              className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
            />
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-slate-100">
              <FileVideo className="h-7 w-7 text-slate-700" />
            </div>
            <h3 className="mt-4 text-lg font-semibold">Drop a meeting video here</h3>
            <p className="mt-2 text-sm text-slate-600">Or click to choose a file from your device.</p>
            <button className="mt-5 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800">
              Select recording
            </button>
          </div>
        )}

        {(uploading || processing) && (
          <div className="mt-6 rounded-lg border border-slate-200 bg-slate-50 p-5">
            <div className="flex items-center gap-3">
              {uploading ? (
                <Upload className="h-5 w-5 animate-pulse text-slate-900" />
              ) : (
                <div className="h-5 w-5 rounded-full border-2 border-slate-900 border-t-transparent animate-spin" />
              )}
              <div>
                <p className="text-sm font-medium text-slate-900">
                  {uploading ? 'Uploading recording' : getStatusMessage(status)}
                </p>
                <p className="text-xs text-slate-500">
                  {videoId ? `Meeting ID: ${videoId}` : 'Preparing your meeting workspace'}
                </p>
              </div>
            </div>

            <div className="mt-4 h-2 rounded-full bg-slate-200">
              <div className="h-2 rounded-full bg-slate-900 transition-all duration-300" style={{ width: `${progress}%` }} />
            </div>
            <p className="mt-2 text-sm text-slate-600">{progress}% complete</p>
          </div>
        )}

        {error && (
          <div className="mt-4 rounded-md border border-rose-200 bg-rose-50 p-4">
            <div className="flex items-center gap-2">
              <AlertCircle className="h-5 w-5 text-rose-600" />
              <p className="text-sm text-rose-800">{error}</p>
            </div>
          </div>
        )}

        {status === 'completed' && (
          <div className="mt-4 rounded-md border border-emerald-200 bg-emerald-50 p-4">
            <div className="flex items-center gap-2">
              <CheckCircle className="h-5 w-5 text-emerald-600" />
              <p className="text-sm text-emerald-800">Meeting processed successfully. The transcript file is ready to download.</p>
            </div>
          </div>
        )}
      </section>

      <aside className="rounded-lg border border-slate-200 bg-white p-6">
        <div className="flex items-center gap-2 text-blue-700">
          <Sparkles className="h-5 w-5" />
          <p className="text-sm font-medium">What improves after upload</p>
        </div>

        <div className="mt-4 space-y-4 text-sm text-slate-600">
          <div className="rounded-md bg-slate-50 p-4">
            <p className="font-medium text-slate-900">Long meetings become easier to review</p>
            <p className="mt-1">A clean transcript file, speaker-aware meeting insights, and a top-level overview help you review the conversation without digging through raw video.</p>
          </div>
          <div className="rounded-md bg-slate-50 p-4">
            <p className="font-medium text-slate-900">Assistant responses stay grounded</p>
            <p className="mt-1">The Q&A panel shows a direct answer, supporting evidence, and useful follow-up prompts.</p>
          </div>
          <div className="rounded-md bg-slate-50 p-4">
            <p className="font-medium text-slate-900">Meeting library is easier to manage</p>
            <p className="mt-1">You can track which recordings are ready, in progress, or need attention from one place.</p>
          </div>
        </div>

        <div className="mt-6 rounded-md border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600">
          Supported formats: MP4, AVI, MOV, WMV, WebM<br />
          Suggested max size: {MAX_FILE_SIZE_MB}MB
        </div>
      </aside>
    </div>
  );
};

export default VideoUpload;
