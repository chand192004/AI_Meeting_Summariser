import asyncio
import sys
import os
from pathlib import Path
from typing import Dict, Any
import json

# Add the parent directory to the path to import existing scripts
sys.path.append(str(Path(__file__).parent.parent.parent))

class VideoProcessor:
    def __init__(self):
        self.transcriber = None
        self.diarizer = None
        self.chat_model = None

    def _get_transcriber(self):
        if self.transcriber is None:
            from transcribe import Transcriber
            self.transcriber = Transcriber()
        return self.transcriber

    def _get_diarizer(self):
        if self.diarizer is None:
            from diarize import Diarizer
            self.diarizer = Diarizer()
        return self.diarizer

    def _get_chat_model(self):
        if self.chat_model is None:
            from dotenv import load_dotenv
            import importlib.util

            project_root = Path(__file__).parent.parent.parent
            load_dotenv(project_root / ".env")
            spec = importlib.util.spec_from_file_location("langchain", project_root / "langchain.py")
            langchain_module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(langchain_module)
            self.chat_model = langchain_module.HuggingFaceChatModel()
        return self.chat_model
    
    async def extract_audio(self, video_path: str, video_id: str) -> str:
        """Extract audio from video file"""
        return await asyncio.to_thread(self._extract_audio_sync, video_path, video_id)

    def _extract_audio_sync(self, video_path: str, video_id: str) -> str:
        try:
            from video_to_audio import AudioExtractor

            # Create processed directory if it doesn't exist
            processed_dir = Path("processed")
            processed_dir.mkdir(exist_ok=True)
            
            # Initialize AudioExtractor with video path
            audio_extractor = AudioExtractor(video_path)
            
            # Extract audio
            audio_path = processed_dir / f"{video_id}_extracted.wav"
            extracted_path = audio_extractor.extract_audio(str(audio_path), format='wav', sample_rate=16000, mono=True)
            
            # Normalize audio
            normalized_path = processed_dir / f"{video_id}_normalized.wav"
            audio_extractor.preprocess_audio(extracted_path, str(normalized_path))
            
            return str(normalized_path)
        except Exception as e:
            raise Exception(f"Audio extraction failed: {str(e)}")
    
    async def transcribe_audio(self, audio_path: str) -> Dict[str, Any]:
        """Transcribe audio to text"""
        return await asyncio.to_thread(self._transcribe_audio_sync, audio_path)

    def _transcribe_audio_sync(self, audio_path: str) -> Dict[str, Any]:
        try:
            # Use the existing transcribe.py logic
            result = self._get_transcriber().transcribe(audio_path, language="en")
            result.setdefault("language", "en")
            result.setdefault("segments", [])
            result.setdefault("text", " ".join(segment.get("text", "").strip() for segment in result["segments"]).strip())
            return result
        except Exception as e:
            raise Exception(f"Transcription failed: {str(e)}")
    
    async def diarize_audio(self, audio_path: str, transcription_result: Dict[str, Any]) -> Dict[str, Any]:
        """Perform speaker diarization"""
        return await asyncio.to_thread(self._diarize_audio_sync, audio_path, transcription_result)

    def _diarize_audio_sync(self, audio_path: str, transcription_result: Dict[str, Any]) -> Dict[str, Any]:
        try:
            # Use the existing diarize.py logic
            json_path = f"processed/{Path(audio_path).stem}_diarized.json"
            csv_path = f"processed/{Path(audio_path).stem}_diarized.csv"
            
            result = self._get_diarizer().diarize(
                audio_path, 
                transcription_result, 
                save_json_path=json_path,
                save_csv_path=csv_path
            )
            
            # Load the diarized results
            with open(json_path, 'r') as f:
                diarized_data = json.load(f)
            
            return diarized_data
        except Exception as e:
            return self._fallback_diarization(transcription_result, str(e))
    
    async def generate_summary(self, diarization_result: Dict[str, Any]) -> str:
        """Generate summary using LangChain"""
        return await asyncio.to_thread(self._generate_summary_sync, diarization_result)

    def _generate_summary_sync(self, diarization_result: Dict[str, Any]) -> str:
        try:
            # Create transcript text from diarization result
            transcript_text = self._create_transcript_text(diarization_result)
            
            # Generate summary using the existing langchain.py logic
            summary_template = """
            You are an expert academic meeting assistant.
            Write a clear, practical meeting summary for someone who did not attend.
            Keep the writing concise, grounded in the transcript, and easy to scan.

            Use exactly these sections:
            Overview
            Key Topics
            Decisions
            Action Items
            Speaker Notes

            Rules:
            - Use short paragraphs or bullets.
            - If a section is not supported by the transcript, say "Not clearly stated in the transcript."
            - Do not invent decisions or action items.
            
            Transcript:
            {transcript}
            
            Summary:
            """
            
            try:
                return self._get_chat_model().run(summary_template, transcript=transcript_text)
            except Exception as model_error:
                return self._fallback_summary(diarization_result, str(model_error))
        except Exception as e:
            raise Exception(f"Summary generation failed: {str(e)}")
    
    def _create_transcript_text(self, diarization_result: Dict[str, Any]) -> str:
        """Create formatted transcript text from diarization result"""
        transcript_lines = []
        
        if 'segments' in diarization_result:
            for segment in diarization_result['segments']:
                speaker = segment.get('speaker', 'UNKNOWN')
                text = segment.get('text', '')
                start_time = segment.get('start', 0)
                end_time = segment.get('end', 0)
                
                # Format timestamp
                start_str = self._format_timestamp(start_time)
                end_str = self._format_timestamp(end_time)
                
                line = f"[{start_str} --> {end_str}] {speaker}: {text}"
                transcript_lines.append(line)
        
        return '\n'.join(transcript_lines)

    def _fallback_diarization(self, transcription_result: Dict[str, Any], reason: str) -> Dict[str, Any]:
        segments = []
        for segment in transcription_result.get("segments", []):
            enriched = dict(segment)
            enriched["speaker"] = enriched.get("speaker") or "SPEAKER_00"
            segments.append(enriched)

        return {
            "text": transcription_result.get("text", ""),
            "segments": segments,
            "language": transcription_result.get("language", "en"),
            "speakers": [{"id": "SPEAKER_00", "label": "Fallback speaker"}],
            "diarization_warning": f"Speaker diarization was skipped: {reason}",
        }

    def _fallback_summary(self, diarization_result: Dict[str, Any], reason: str) -> str:
        segments = diarization_result.get("segments", [])
        speaker_names = sorted({segment.get("speaker", "SPEAKER_00") for segment in segments})
        preview = " ".join(segment.get("text", "").strip() for segment in segments[:8]).strip()
        speaker_line = ", ".join(speaker_names) if speaker_names else "SPEAKER_00"

        return (
            "Overview\n"
            f"{preview or 'Transcript text was generated, but no concise overview could be produced.'}\n\n"
            "Key Topics\n"
            "- Review the transcript segments below for the main discussion points.\n\n"
            "Decisions\n"
            "- Not clearly stated in the transcript.\n\n"
            "Action Items\n"
            "- Not clearly stated in the transcript.\n\n"
            "Speaker Notes\n"
            f"- Speakers detected: {speaker_line}\n"
            f"- AI summary generation was skipped: {reason}"
        )
    
    def _format_timestamp(self, seconds: float) -> str:
        """Format timestamp in HH:MM:SS.mmm format"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = seconds % 60
        return f"{hours:02d}:{minutes:02d}:{secs:06.3f}"
