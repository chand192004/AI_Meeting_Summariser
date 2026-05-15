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
import sys

# Add the parent directory to the path to import existing scripts
sys.path.append(str(Path(__file__).parent.parent))

from transcribe import Transcriber
import importlib.util

# Import the local langchain module as a module to avoid conflicts
spec = importlib.util.spec_from_file_location("langchain", Path(__file__).parent.parent / "langchain.py")
langchain_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(langchain_module)

app = FastAPI(title="AI Academic Assistant", version="1.0.0")

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],  # React frontend
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize services
transcriber = Transcriber()
chat_model = langchain_module.HuggingFaceChatModel()

# Create directories
UPLOAD_DIR = Path("uploads")
PROCESSED_DIR = Path("processed")
UPLOAD_DIR.mkdir(exist_ok=True)
PROCESSED_DIR.mkdir(exist_ok=True)

# In-memory storage for demo (in production, use a proper database)
videos_data = {}

class QuestionRequest(BaseModel):
    video_id: str
    question: str

class QuestionResponse(BaseModel):
    answer: str

class VideoStatusResponse(BaseModel):
    video_id: str
    status: str
    progress: int
    transcript: Optional[str] = None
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
        
        # Store video data
        videos_data[video_id] = {
            "video_id": video_id,
            "original_filename": file.filename,
            "video_path": str(video_path),
            "status": "uploaded",
            "progress": 0,
            "transcript": None,
            "summary": None,
            "created_at": datetime.now()
        }
        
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
    if video_id not in videos_data:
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
        if video_id not in videos_data:
            return
        
        video_data = videos_data[video_id]
        video_path = video_data["video_path"]
        
        # Step 1: Extract audio (20%)
        video_data["status"] = "extracting_audio"
        video_data["progress"] = 20
        
        # Extract audio using video_to_audio.py
        from video_to_audio import AudioExtractor
        audio_extractor = AudioExtractor(video_path)
        audio_path = PROCESSED_DIR / f"{video_id}_extracted.wav"
        extracted_path = audio_extractor.extract_audio(str(audio_path), format='wav', sample_rate=16000, mono=True)
        
        # Step 2: Transcribe (60%)
        video_data["status"] = "transcribing"
        video_data["progress"] = 60
        
        # Transcribe audio
        transcription_result = transcriber.transcribe(str(extracted_path), language="en")
        
        # Format transcript
        transcript_text = ""
        for seg in transcription_result.get("segments", []):
            start = transcriber._format_timestamp(seg.get("start"))
            end = transcriber._format_timestamp(seg.get("end"))
            text = seg.get("text", "").strip()
            transcript_text += f"[{start} --> {end}] {text}\n"
        
        video_data["transcript"] = transcript_text
        
        # Step 3: Generate summary (90%)
        video_data["status"] = "summarizing"
        video_data["progress"] = 90
        
        # Generate summary using langchain
        summary_template = """
        You are an expert academic assistant. Please provide a comprehensive summary of the following meeting transcript.
        Include:
        1. Main topics discussed
        2. Key decisions made
        3. Action items identified
        4. Important insights and conclusions
        
        Transcript:
        {transcript}
        
        Summary:
        """
        
        summary = chat_model.run(summary_template, transcript=transcript_text)
        video_data["summary"] = summary
        
        # Step 4: Completed (100%)
        video_data["status"] = "completed"
        video_data["progress"] = 100
        
    except Exception as e:
        video_data["status"] = f"error: {str(e)}"
        video_data["progress"] = 0

@app.get("/video-status/{video_id}", response_model=VideoStatusResponse)
async def get_video_status(video_id: str):
    """Get processing status of a video"""
    if video_id not in videos_data:
        raise HTTPException(status_code=404, detail="Video not found")
    
    video_data = videos_data[video_id]
    
    return VideoStatusResponse(
        video_id=video_id,
        status=video_data["status"],
        progress=video_data["progress"],
        transcript=video_data.get("transcript"),
        summary=video_data.get("summary")
    )

@app.post("/ask-question", response_model=QuestionResponse)
async def ask_question(request: QuestionRequest):
    """Ask a question about the video content"""
    try:
        if request.video_id not in videos_data:
            raise HTTPException(status_code=404, detail="Video not found")
        
        video_data = videos_data[request.video_id]
        
        if not video_data.get("transcript"):
            raise HTTPException(status_code=400, detail="Video not processed yet")
        
        # Use the transcript as context for Q&A
        answer = chat_model.answer_question(
            question=request.question,
            context=video_data["transcript"],
            concise=True
        )
        
        return QuestionResponse(answer=answer)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Q&A failed: {str(e)}")

@app.get("/videos")
async def list_videos():
    """List all processed videos"""
    videos_list = []
    for video_id, video_data in videos_data.items():
        videos_list.append({
            "video_id": video_id,
            "original_filename": video_data["original_filename"],
            "status": video_data["status"],
            "progress": video_data["progress"],
            "created_at": video_data["created_at"].isoformat()
        })
    return {"videos": videos_list}

@app.delete("/video/{video_id}")
async def delete_video(video_id: str):
    """Delete a video and all its data"""
    try:
        if video_id not in videos_data:
            raise HTTPException(status_code=404, detail="Video not found")
        
        video_data = videos_data[video_id]
        
        # Delete video file
        video_path = Path(video_data["video_path"])
        if video_path.exists():
            video_path.unlink()
        
        # Delete from memory
        del videos_data[video_id]
        
        return {"message": "Video deleted successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Deletion failed: {str(e)}")

@app.get("/")
async def root():
    return {"message": "AI Academic Assistant API"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
