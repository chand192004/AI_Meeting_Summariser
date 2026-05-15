export interface MeetingInsights {
  speaker_count: number;
  speakers: string[];
  segment_count: number;
  duration_seconds: number;
  duration_label: string;
  word_count: number;
  summary_preview: string[];
  topic_samples: string[];
}

export interface Video {
  video_id: string;
  original_filename: string;
  status: string;
  progress: number;
  created_at: string;
  updated_at: string;
}

export interface VideoData extends Video {
  summary?: string;
  insights?: MeetingInsights;
  transcript_ready?: boolean;
  transcript_download_url?: string;
  transcript_filename?: string;
}

export interface LibrarySummary {
  total: number;
  completed: number;
  processing: number;
  failed: number;
}

export interface AssistantAnswerSection {
  title: string;
  content: string;
}

export interface QuestionResponse {
  answer: string;
  relevant_chunks: string[];
  answer_sections: AssistantAnswerSection[];
  follow_up_questions: string[];
  grounded: boolean;
}
