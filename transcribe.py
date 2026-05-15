import os
import time
from typing import Optional, Dict, Any


class Transcriber:

    def __init__(
        self,
        model_name: str = "tiny",
        device: str = "cpu",
        compute_type: str = "int8",
        batch_size: int = 16,
        download_folder: str = "whisperx_models",
    ):
        self.model_name = model_name
        self.device = device
        self.compute_type = compute_type
        self.batch_size = batch_size
        self.download_folder = download_folder
        # ensure download folder exists
        os.makedirs(self.download_folder, exist_ok=True)

    @staticmethod
    def _format_timestamp(seconds: float) -> str:
        """Convert seconds to HH:MM:SS.mmm format."""
        if seconds is None:
            return "00:00:00.000"
        m, s = divmod(seconds, 60)
        h, m = divmod(int(m), 60)
        return f"{h:02d}:{m:02d}:{s:06.3f}"

    def transcribe(
        self,
        audio_file: str,
        language: Optional[str] = None,
        output_file: str = "transcription_with_timestamps.txt",
    ) -> Dict[str, Any]:
        """
        Transcribe an audio file using WhisperX and save the result with timestamps.
        Returns the WhisperX result dict.
        """
        try:
            result = self._transcribe_with_whisperx(audio_file, language)
        except Exception as whisperx_error:
            print(f"WhisperX transcription failed, falling back to faster-whisper: {whisperx_error}")
            result = self._transcribe_with_faster_whisper(audio_file, language)

        self._write_timestamped_transcript(result, output_file)
        return result

    def _transcribe_with_whisperx(self, audio_file: str, language: Optional[str]) -> Dict[str, Any]:
        import whisperx

        print(f"Loading ASR model '{self.model_name}'...")
        model = whisperx.load_model(
            self.model_name,
            self.device,
            compute_type=self.compute_type,
            download_root=self.download_folder,
        )
        print("Model loaded successfully.")

        audio = whisperx.load_audio(audio_file)
        print("Running transcription...")
        start_time = time.time()

        result = model.transcribe(audio, batch_size=self.batch_size, language=language)

        elapsed = time.time() - start_time
        print(f"Transcription completed in {elapsed:.1f}s.")

        result.setdefault("language", language or "en")
        result.setdefault("text", " ".join(seg.get("text", "").strip() for seg in result.get("segments", [])).strip())
        return result

    def _transcribe_with_faster_whisper(self, audio_file: str, language: Optional[str]) -> Dict[str, Any]:
        from faster_whisper import WhisperModel

        print(f"Loading faster-whisper model '{self.model_name}'...")
        model = WhisperModel(
            self.model_name,
            device=self.device,
            compute_type=self.compute_type,
            download_root=self.download_folder,
        )

        print("Running faster-whisper transcription...")
        start_time = time.time()
        segments_iter, info = model.transcribe(
            audio_file,
            language=language,
            beam_size=1,
            vad_filter=False,
        )

        segments = []
        for segment in segments_iter:
            text = (segment.text or "").strip()
            segments.append({
                "start": float(segment.start or 0),
                "end": float(segment.end or 0),
                "text": text,
            })

        elapsed = time.time() - start_time
        detected_language = getattr(info, "language", None) or language or "en"
        print(f"faster-whisper transcription completed in {elapsed:.1f}s.")

        return {
            "segments": segments,
            "text": " ".join(segment["text"] for segment in segments).strip(),
            "language": detected_language,
            "transcription_engine": "faster-whisper",
        }

    def _write_timestamped_transcript(self, result: Dict[str, Any], output_file: str):
        formatted_text = ""
        for seg in result.get("segments", []):
            start = self._format_timestamp(seg.get("start"))
            end = self._format_timestamp(seg.get("end"))
            text = seg.get("text", "").strip()
            formatted_text += f"[{start} --> {end}] {text}\n"

        # Save to file
        with open(output_file, "w", encoding="utf-8") as f:
            f.write(formatted_text.strip())

        print(f"Transcription with timestamps saved to '{output_file}'")


# Example usage:
if __name__ == "__main__":
    tr = Transcriber()
    res = tr.transcribe("meeting.wav", language="en", output_file="transcription_with_timestamps.txt")
    print(res)
