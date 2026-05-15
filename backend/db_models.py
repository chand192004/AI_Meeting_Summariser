from sqlalchemy import create_engine, Column, String, Integer, DateTime, Text, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import datetime
from typing import List, Optional, Dict, Any
import json

Base = declarative_base()

class VideoProcessing(Base):
    __tablename__ = "video_processing"
    
    video_id = Column(String, primary_key=True)
    original_filename = Column(String)
    video_path = Column(String)
    status = Column(String)  # uploaded, processing, completed, error
    progress = Column(Integer)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

class Transcript(Base):
    __tablename__ = "transcripts"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    video_id = Column(String)
    text = Column(Text)
    segments = Column(JSON)  # Store segments as JSON
    language = Column(String)
    speakers = Column(JSON)  # Store speaker information
    created_at = Column(DateTime, default=datetime.now)

class Summary(Base):
    __tablename__ = "summaries"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    video_id = Column(String)
    content = Column(Text)
    generated_at = Column(DateTime, default=datetime.now)

class Embedding(Base):
    __tablename__ = "embeddings"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    video_id = Column(String)
    chunk_text = Column(Text)
    embedding = Column(JSON)  # Store embedding vector as JSON
    chunk_metadata = Column(JSON)  # Store additional metadata like speaker, timestamp
    created_at = Column(DateTime, default=datetime.now)

class Database:
    def __init__(self):
        self.engine = create_engine("sqlite:///./academic_assistant.db")
        Base.metadata.create_all(bind=self.engine)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
    
    def get_session(self):
        return self.SessionLocal()
    
    def create_processing_record(self, record: VideoProcessing):
        session = self.get_session()
        try:
            session.add(record)
            session.commit()
        finally:
            session.close()
    
    def get_processing_record(self, video_id: str) -> Optional[VideoProcessing]:
        session = self.get_session()
        try:
            return session.query(VideoProcessing).filter(VideoProcessing.video_id == video_id).first()
        finally:
            session.close()
    
    def update_processing_status(self, video_id: str, status: str, progress: int):
        session = self.get_session()
        try:
            record = session.query(VideoProcessing).filter(VideoProcessing.video_id == video_id).first()
            if record:
                record.status = status
                record.progress = progress
                record.updated_at = datetime.now()
                session.commit()
        finally:
            session.close()
    
    def create_transcript(self, transcript: Transcript):
        session = self.get_session()
        try:
            session.add(transcript)
            session.commit()
        finally:
            session.close()
    
    def get_transcript(self, video_id: str) -> Optional[Transcript]:
        session = self.get_session()
        try:
            return session.query(Transcript).filter(Transcript.video_id == video_id).first()
        finally:
            session.close()

    def serialize_transcript(self, transcript: Optional[Transcript]) -> Optional[Dict[str, Any]]:
        if not transcript:
            return None

        return {
            "video_id": transcript.video_id,
            "text": transcript.text,
            "segments": transcript.segments or [],
            "language": transcript.language,
            "speakers": transcript.speakers or [],
            "created_at": transcript.created_at.isoformat() if transcript.created_at else None,
        }
    
    def update_transcript_with_speakers(self, video_id: str, diarization_result: Dict[str, Any]):
        session = self.get_session()
        try:
            transcript = session.query(Transcript).filter(Transcript.video_id == video_id).first()
            if transcript:
                transcript.speakers = diarization_result.get("speakers", [])
                # Update segments with speaker information
                if "segments" in diarization_result:
                    transcript.segments = diarization_result["segments"]
                session.commit()
        finally:
            session.close()
    
    def create_summary(self, summary: Summary):
        session = self.get_session()
        try:
            session.add(summary)
            session.commit()
        finally:
            session.close()
    
    def get_summary(self, video_id: str) -> Optional[Summary]:
        session = self.get_session()
        try:
            return session.query(Summary).filter(Summary.video_id == video_id).first()
        finally:
            session.close()
    
    def create_embedding(self, embedding: Embedding):
        session = self.get_session()
        try:
            session.add(embedding)
            session.commit()
        finally:
            session.close()
    
    def get_embeddings(self, video_id: str) -> List[Embedding]:
        session = self.get_session()
        try:
            return session.query(Embedding).filter(Embedding.video_id == video_id).all()
        finally:
            session.close()
    
    def get_all_videos(self) -> List[Dict[str, Any]]:
        session = self.get_session()
        try:
            videos = session.query(VideoProcessing).all()
            result = []
            for video in videos:
                result.append({
                    "video_id": video.video_id,
                    "original_filename": video.original_filename,
                    "status": video.status,
                    "progress": video.progress,
                    "created_at": video.created_at.isoformat(),
                    "updated_at": video.updated_at.isoformat()
                })
            return result
        finally:
            session.close()
    
    def delete_video_data(self, video_id: str):
        session = self.get_session()
        try:
            # Delete embeddings
            session.query(Embedding).filter(Embedding.video_id == video_id).delete()
            # Delete summary
            session.query(Summary).filter(Summary.video_id == video_id).delete()
            # Delete transcript
            session.query(Transcript).filter(Transcript.video_id == video_id).delete()
            # Delete processing record
            session.query(VideoProcessing).filter(VideoProcessing.video_id == video_id).delete()
            session.commit()
        finally:
            session.close()
