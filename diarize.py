import os
import time
import json
import pandas as pd
import whisperx
from whisperx.diarize import DiarizationPipeline
from typing import Optional, Tuple, Dict, Any
import warnings
warnings.filterwarnings("ignore", category=UserWarning)


class Diarizer:
    """
    Minimal wrapper class ONLY for diarization.
    - Loads/uses pyannote diarization model (cached in memory)
    - Accepts ASR result from outside (transcription class)
    - Outputs diarized JSON + CSV
    """

    def __init__(self, cache_dir: str = "models", hf_token: Optional[str] = None, device: str = "cpu"):
        self.hf_token = os.getenv("HF_TOKEN")
        self.device = device

        # Setup model cache directory
        self.cache_dir = os.path.abspath(cache_dir)
        os.makedirs(self.cache_dir, exist_ok=True)

        os.environ["HF_HOME"] = self.cache_dir
        os.environ["HUGGINGFACE_HUB_CACHE"] = self.cache_dir
        os.environ["TRANSFORMERS_CACHE"] = self.cache_dir
        os.environ["PYANNOTE_CACHE"] = self.cache_dir

        # In-process cache for diarization pipeline
        self._pipeline = None

    def _get_pipeline(self):
        """Load diarization pipeline once and reuse."""
        if self._pipeline is None:
            print("Loading diarization pipeline (first time)...")
            self._pipeline = DiarizationPipeline(
                self.hf_token,
                device=self.device
            )
        return self._pipeline

    def diarize(
        self,
        audio_file: str,
        asr_result: Dict[str, Any],
        min_speakers: int | None = None,
        max_speakers: int | None = None,
        save_json_path: str = "diarized_result.json",
        save_csv_path: str = "diarized_result.csv"
    ) -> Tuple[Dict[str, Any], pd.DataFrame]:

        print("\nLoading diarization pipeline...")
        pipeline = self._get_pipeline()

        audio = whisperx.load_audio(audio_file)

        print("Running diarization...")
        start = time.time()
        if min_speakers is None and max_speakers is None:
            diarization = pipeline(audio)
        else:
            diarization = pipeline(audio, min_speakers=min_speakers, max_speakers=max_speakers)
        elapsed = time.time() - start

        print(f"Diarization completed in {elapsed:.1f}s.")

        print("Assigning speakers to ASR segments...")
        merged_result = whisperx.assign_word_speakers(diarization, asr_result)

        # Build dataframe
        rows = []
        for seg in merged_result.get("segments", []):
            rows.append({
                "start": seg.get("start"),
                "end": seg.get("end"),
                "speaker": seg.get("speaker"),
                "text": seg.get("text", "").strip()
            })
        df = pd.DataFrame(rows)

        df.to_csv(save_csv_path, index=False)
        print(f"Saved CSV: {save_csv_path}")

        with open(save_json_path, "w", encoding="utf-8") as f:
            json.dump(merged_result, f, ensure_ascii=False, indent=2)
        print(f"Saved JSON: {save_json_path}")

        return merged_result, df


if __name__ == "__main__":
    from transcribe import Transcriber
    
    tr = Transcriber()
    asr_result = tr.transcribe("meeting.wav", language="en", output_file="transcription_with_timestamps.txt")

    
    diarizer = Diarizer()

    merged, df = diarizer.diarize(
        audio_file="meeting.wav",
        asr_result=asr_result,
        min_speakers=1,
        max_speakers=4
    )

    print(df.head())