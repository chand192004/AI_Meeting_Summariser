from fastapi import FastAPI, File, UploadFile, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import List, Optional
import os
import uuid
import shutil
from pathlib import Path
import asyncio
from datetime import datetime

# Simplified database models for demo
class Database:
    def __init__(self):
        self.records = {}
    
    def create_processing_record(self, record):
        self.records[record.video_id] = record
    
    def get_processing_record(self, video_id):
        return self.records.get(video_id)
    
    def update_processing_status(self, video_id, status, progress):
        if video_id in self.records:
            self.records[video_id].status = status
            self.records[video_id].progress = progress
    
    def create_transcript(self, transcript):
        pass
    
    def update_transcript_with_speakers(self, video_id, diarization_result):
        pass
    
    def create_summary(self, summary):
        pass
    
    def get_transcript(self, video_id):
        return None
    
    def get_summary(self, video_id):
        return None
    
    def get_all_videos(self):
        return list(self.records.values())
    
    def delete_video_data(self, video_id):
        if video_id in self.records:
            del self.records[video_id]

class VideoProcessing:
    def __init__(self, video_id, original_filename, video_path, status, progress):
        self.video_id = video_id
        self.original_filename = original_filename
        self.video_path = video_path
        self.status = status
        self.progress = progress

class Transcript:
    def __init__(self, video_id, text, segments, language):
        self.video_id = video_id
        self.text = text
        self.segments = segments
        self.language = language

class Summary:
    def __init__(self, video_id, content, generated_at):
        self.video_id = video_id
        self.content = content
        self.generated_at = generated_at

# Simplified processor for demo
class VideoProcessor:
    async def extract_audio(self, video_path, video_id):
        # Simulate processing
        await asyncio.sleep(2)
        return f"processed/{video_id}_audio.wav"
    
    async def transcribe_audio(self, audio_path):
        # Simulate transcription
        await asyncio.sleep(3)
        return {
            "text": "This is a sample transcription of the video content.",
            "segments": [{"start": 0, "end": 5, "text": "Sample text"}],
            "language": "en"
        }
    
    async def diarize_audio(self, audio_path, transcription_result):
        # Simulate diarization
        await asyncio.sleep(3)
        return {"speakers": [{"id": "SPEAKER_00", "segments": []}]}
    
    async def generate_summary(self, diarization_result):
        # Simulate summary generation
        await asyncio.sleep(2)
        return "This is a sample summary of the video content."

# Simplified QA service
class QAService:
    async def create_embeddings(self, video_id, diarization_result):
        # Simulate embedding creation
        await asyncio.sleep(2)
    
    async def answer_question(self, video_id, question):
        # Simulate Q&A
        await asyncio.sleep(1)
        return "This is a sample answer to your question.", ["Sample context chunk"]

app = FastAPI(title="AI Academic Assistant", version="1.0.0")

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize services
db = Database()
video_processor = VideoProcessor()
qa_service = QAService()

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

class VideoStatusResponse(BaseModel):
    video_id: str
    status: str
    progress: int
    transcript: Optional[dict] = None
    summary: Optional[str] = None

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
        
        # Step 1: Extract audio (20%)
        db.update_processing_status(video_id, "extracting_audio", 20)
        audio_path = await video_processor.extract_audio(video_path, video_id)
        
        # Step 2: Transcribe (40%)
        db.update_processing_status(video_id, "transcribing", 40)
        transcription_result = await video_processor.transcribe_audio(audio_path)
        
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
        diarization_result = await video_processor.diarize_audio(audio_path, transcription_result)
        
        # Update transcript with speaker information
        db.update_transcript_with_speakers(video_id, diarization_result)
        
        # Step 4: Generate summary (80%)
        db.update_processing_status(video_id, "summarizing", 80)
        summary = await video_processor.generate_summary(diarization_result)
        
        # Save summary
        summary_record = Summary(
            video_id=video_id,
            content=summary,
            generated_at=datetime.now()
        )
        db.create_summary(summary_record)
        
        # Step 5: Create embeddings for Q&A (100%)
        db.update_processing_status(video_id, "creating_embeddings", 95)
        await qa_service.create_embeddings(video_id, diarization_result)
        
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
    
    if record.status == "completed":
        transcript = db.get_transcript(video_id)
        summary_record = db.get_summary(video_id)
        if summary_record:
            summary = summary_record.content
    
    return VideoStatusResponse(
        video_id=video_id,
        status=record.status,
        progress=record.progress,
        transcript=transcript,
        summary=summary
    )

@app.post("/ask-question", response_model=QuestionResponse)
async def ask_question(request: QuestionRequest):
    """Ask a question about the video content"""
    try:
        answer, relevant_chunks = await qa_service.answer_question(
            request.video_id, 
            request.question
        )
        
        return QuestionResponse(
            answer=answer,
            relevant_chunks=relevant_chunks
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Q&A failed: {str(e)}")

@app.get("/videos")
async def list_videos():
    """List all processed videos"""
    videos = db.get_all_videos()
    return {"videos": videos}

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
