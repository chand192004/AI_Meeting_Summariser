from fastapi import FastAPI, File, UploadFile, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import os
import uuid
import shutil
from pathlib import Path
import asyncio
from datetime import datetime
import re

from db_models import Database, VideoProcessing, Transcript, Summary

app = FastAPI(title="AI Academic Assistant", version="1.0.0")

CORS_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3001",
]

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize services
db = Database()
video_processor = None
qa_service = None

# Create directories
UPLOAD_DIR = Path("uploads")
PROCESSED_DIR = Path("processed")
UPLOAD_DIR.mkdir(exist_ok=True)
PROCESSED_DIR.mkdir(exist_ok=True)

class QuestionRequest(BaseModel):
    video_id: str
    question: str

class QuestionResponse(BaseModel):
    answer: str
    relevant_chunks: List[str]
    answer_sections: List[Dict[str, str]]
    follow_up_questions: List[str]
    grounded: bool

class VideoStatusResponse(BaseModel):
    video_id: str
    original_filename: str
    status: str
    progress: int
    summary: Optional[str] = None
    insights: Optional[dict] = None
    transcript_ready: bool = False
    transcript_download_url: Optional[str] = None
    transcript_filename: Optional[str] = None
    created_at: str
    updated_at: str


def format_duration(seconds: float) -> str:
    total_seconds = max(0, int(seconds))
    hours = total_seconds // 3600
    minutes = (total_seconds % 3600) // 60
    secs = total_seconds % 60
    if hours:
        return f"{hours}h {minutes}m {secs}s"
    if minutes:
        return f"{minutes}m {secs}s"
    return f"{secs}s"


def format_transcript_timestamp(seconds: float) -> str:
    total_milliseconds = max(0, int(seconds * 1000))
    hours = total_milliseconds // 3_600_000
    minutes = (total_milliseconds % 3_600_000) // 60_000
    secs = (total_milliseconds % 60_000) // 1000
    milliseconds = total_milliseconds % 1000
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{milliseconds:03d}"


def build_transcript_download_name(original_filename: str) -> str:
    raw_stem = Path(original_filename or "meeting").stem
    safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", raw_stem).strip("._") or "meeting"
    return f"{safe_stem}_transcript.txt"


def build_transcript_file_path(video_id: str) -> Path:
    return PROCESSED_DIR / f"{video_id}_transcript.txt"


def build_transcript_file_content(original_filename: str, transcript: Optional[dict]) -> str:
    header = [
        f"Meeting transcript: {original_filename}",
        "",
    ]

    if not transcript:
        return "\n".join(header + ["Transcript content is not available yet.", ""])

    segments = transcript.get("segments", []) or []
    if segments:
        body = []
        for segment in segments:
            speaker = segment.get("speaker") or "SPEAKER_00"
            start = format_transcript_timestamp(segment.get("start") or 0)
            end = format_transcript_timestamp(segment.get("end") or 0)
            text = re.sub(r"\s+", " ", (segment.get("text") or "").strip())
            if not text:
                continue
            body.append(f"[{start} - {end}] {speaker}: {text}")

        if body:
            return "\n".join(header + body + [""])

    transcript_text = (transcript.get("text") or "").strip()
    if transcript_text:
        paragraphs = [line.strip() for line in transcript_text.splitlines() if line.strip()]
        return "\n".join(header + paragraphs + [""])

    return "\n".join(header + ["Transcript content is not available yet.", ""])


def ensure_transcript_file(video_id: str, original_filename: str, transcript: Optional[dict]) -> Optional[Path]:
    if not transcript:
        return None

    transcript_path = build_transcript_file_path(video_id)
    transcript_path.write_text(
        build_transcript_file_content(original_filename, transcript),
        encoding="utf-8",
    )
    return transcript_path


def build_meeting_insights(transcript: Optional[dict], summary: Optional[str]) -> Optional[dict]:
    if not transcript and not summary:
        return None

    segments = transcript.get("segments", []) if transcript else []
    valid_segments = [segment for segment in segments if (segment.get("text") or "").strip()]
    speakers = sorted({(segment.get("speaker") or "SPEAKER_00") for segment in valid_segments})
    duration_seconds = max((segment.get("end") or 0) for segment in valid_segments) if valid_segments else 0
    transcript_text = " ".join((segment.get("text") or "").strip() for segment in valid_segments).strip()
    word_count = len(transcript_text.split()) if transcript_text else 0

    topic_samples = []
    seen = set()
    for segment in valid_segments:
        text = re.sub(r"\s+", " ", (segment.get("text") or "").strip())
        if len(text) < 30:
            continue
        normalized = text.lower()
        if normalized in seen:
            continue
        seen.add(normalized)
        topic_samples.append(text)
        if len(topic_samples) == 3:
            break

    summary_lines = []
    if summary:
        for line in summary.splitlines():
            cleaned = line.strip(" -\t")
            if cleaned:
                summary_lines.append(cleaned)

    return {
        "speaker_count": len(speakers),
        "speakers": speakers,
        "segment_count": len(valid_segments),
        "duration_seconds": duration_seconds,
        "duration_label": format_duration(duration_seconds),
        "word_count": word_count,
        "summary_preview": summary_lines[:5],
        "topic_samples": topic_samples,
    }

def get_video_processor():
    global video_processor
    if video_processor is None:
        from services.processor import VideoProcessor
        video_processor = VideoProcessor()
    return video_processor

def get_qa_service():
    global qa_service
    if qa_service is None:
        from services.qa_service import QAService
        qa_service = QAService()
    return qa_service

@app.post("/upload-video")
async def upload_video(file: UploadFile = File(...)):
    """Upload a video file for processing"""
    if not file.content_type.startswith('video/'):
        raise HTTPException(status_code=400, detail="File must be a video")
    
    # Generate unique ID
    video_id = str(uuid.uuid4())
    
    # Save uploaded file
    file_extension = Path(file.filename).suffix
    video_path = UPLOAD_DIR / f"{video_id}{file_extension}"
    
    try:
        with open(video_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        # Create database record
        processing_record = VideoProcessing(
            video_id=video_id,
            original_filename=file.filename,
            video_path=str(video_path),
            status="uploaded",
            progress=0
        )
        db.create_processing_record(processing_record)
        
        return {
            "video_id": video_id,
            "message": "Video uploaded successfully",
            "status": "uploaded"
        }
    except Exception as e:
        if video_path.exists():
            video_path.unlink()
        raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")

@app.post("/process-video/{video_id}")
async def process_video(video_id: str, background_tasks: BackgroundTasks):
    """Start processing the uploaded video"""
    record = db.get_processing_record(video_id)
    if not record:
        raise HTTPException(status_code=404, detail="Video not found")

    # Add processing task to background
    background_tasks.add_task(process_video_background, video_id)
    
    return {
        "video_id": video_id,
        "message": "Processing started",
        "status": "processing"
    }

async def process_video_background(video_id: str):
    """Background task to process video"""
    try:
        # Update status
        db.update_processing_status(video_id, "processing", 10)
        
        # Get video record
        record = db.get_processing_record(video_id)
        if not record:
            return
        
        video_path = record.video_path
        processor = get_video_processor()
        
        # Step 1: Extract audio (20%)
        db.update_processing_status(video_id, "extracting_audio", 20)
        audio_path = await processor.extract_audio(video_path, video_id)
        
        # Step 2: Transcribe (40%)
        db.update_processing_status(video_id, "transcribing", 40)
        transcription_result = await processor.transcribe_audio(audio_path)
        
        # Save transcript
        transcript = Transcript(
            video_id=video_id,
            text=transcription_result["text"],
            segments=transcription_result["segments"],
            language=transcription_result["language"]
        )
        db.create_transcript(transcript)
        
        # Step 3: Diarize (60%)
        db.update_processing_status(video_id, "diarizing", 60)
        diarization_result = await processor.diarize_audio(audio_path, transcription_result)
        
        # Update transcript with speaker information
        db.update_transcript_with_speakers(video_id, diarization_result)
        transcript_payload = db.serialize_transcript(db.get_transcript(video_id))
        ensure_transcript_file(video_id, record.original_filename, transcript_payload)
        
        # Step 4: Generate summary (80%)
        db.update_processing_status(video_id, "summarizing", 80)
        summary = await processor.generate_summary(diarization_result)
        
        # Save summary
        summary_record = Summary(
            video_id=video_id,
            content=summary,
            generated_at=datetime.now()
        )
        db.create_summary(summary_record)
        
        # Step 5: Create embeddings for Q&A (100%)
        db.update_processing_status(video_id, "creating_embeddings", 95)
        try:
            await get_qa_service().create_embeddings(video_id, diarization_result)
        except Exception as embedding_error:
            print(f"Embedding creation skipped for {video_id}: {embedding_error}")
        
        # Mark as completed
        db.update_processing_status(video_id, "completed", 100)
        
    except Exception as e:
        db.update_processing_status(video_id, f"error: {str(e)}", 0)

@app.get("/video-status/{video_id}", response_model=VideoStatusResponse)
async def get_video_status(video_id: str):
    """Get processing status of a video"""
    record = db.get_processing_record(video_id)
    if not record:
        raise HTTPException(status_code=404, detail="Video not found")
    
    transcript = None
    summary = None
    insights = None
    transcript_ready = False
    transcript_download_url = None
    transcript_filename = None
    
    if record.status == "completed":
        transcript = db.serialize_transcript(db.get_transcript(video_id))
        summary_record = db.get_summary(video_id)
        if summary_record:
            summary = summary_record.content
        insights = build_meeting_insights(transcript, summary)
        transcript_path = ensure_transcript_file(video_id, record.original_filename, transcript)
        transcript_ready = bool(transcript_path and transcript_path.exists())
        if transcript_ready:
            transcript_download_url = f"/video/{video_id}/transcript"
            transcript_filename = build_transcript_download_name(record.original_filename)
    
    return VideoStatusResponse(
        video_id=video_id,
        original_filename=record.original_filename,
        status=record.status,
        progress=record.progress,
        summary=summary,
        insights=insights,
        transcript_ready=transcript_ready,
        transcript_download_url=transcript_download_url,
        transcript_filename=transcript_filename,
        created_at=record.created_at.isoformat() if record.created_at else "",
        updated_at=record.updated_at.isoformat() if record.updated_at else ""
    )


@app.get("/video/{video_id}/transcript")
async def download_transcript(video_id: str):
    """Download the generated transcript file for a meeting."""
    record = db.get_processing_record(video_id)
    if not record:
        raise HTTPException(status_code=404, detail="Video not found")

    transcript = db.serialize_transcript(db.get_transcript(video_id))
    if not transcript:
        raise HTTPException(status_code=404, detail="Transcript not available yet")

    transcript_path = ensure_transcript_file(video_id, record.original_filename, transcript)
    if not transcript_path or not transcript_path.exists():
        raise HTTPException(status_code=500, detail="Transcript file could not be created")

    return FileResponse(
        path=transcript_path,
        media_type="text/plain; charset=utf-8",
        filename=build_transcript_download_name(record.original_filename),
    )

@app.post("/ask-question", response_model=QuestionResponse)
async def ask_question(request: QuestionRequest):
    """Ask a question about the video content"""
    try:
        result = await get_qa_service().answer_question(
            request.video_id, 
            request.question
        )
        
        return QuestionResponse(
            answer=result["answer"],
            relevant_chunks=result["relevant_chunks"],
            answer_sections=result["answer_sections"],
            follow_up_questions=result["follow_up_questions"],
            grounded=result["grounded"],
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Q&A failed: {str(e)}")

@app.get("/videos")
async def list_videos():
    """List all processed videos"""
    videos = db.get_all_videos()
    summary = {
        "total": len(videos),
        "completed": len([video for video in videos if video["status"] == "completed"]),
        "processing": len([video for video in videos if video["status"] not in {"completed"} and not video["status"].startswith("error")]),
        "failed": len([video for video in videos if video["status"].startswith("error")]),
    }
    return {"videos": videos, "summary": summary}

@app.delete("/video/{video_id}")
async def delete_video(video_id: str):
    """Delete a video and all its data"""
    try:
        record = db.get_processing_record(video_id)
        if not record:
            raise HTTPException(status_code=404, detail="Video not found")
        
        # Delete files
        video_path = Path(record.video_path)
        if video_path.exists():
            video_path.unlink()
        transcript_path = build_transcript_file_path(video_id)
        if transcript_path.exists():
            transcript_path.unlink()
        
        # Delete database records
        db.delete_video_data(video_id)
        
        return {"message": "Video deleted successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Deletion failed: {str(e)}")

@app.get("/")
async def root():
    return {"message": "AI Academic Assistant API"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
