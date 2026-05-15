import subprocess
import os
import shutil

class AudioExtractor:
    def __init__(self, video_path: str):
        """
        Initialize the AudioExtractor with a video file.
        :param video_path: Path to the input video file
        """
        if not os.path.exists(video_path):
            raise FileNotFoundError(f"Video file not found: {video_path}")
        if shutil.which("ffmpeg") is None:
            raise RuntimeError("ffmpeg not found on PATH. Install ffmpeg and ensure it's available in PATH.")
        self.video_path = os.path.abspath(video_path)

    def extract_audio(self, output_path: str, format: str = 'wav', sample_rate: int = 16000, mono: bool = True):
        """
        Extract audio from a video using FFmpeg 

        :param output_path: The path where audio will be saved (extension will be appended if not provided)
        :param format: Output format ('wav' or 'mp3')
        :param sample_rate: Target sample rate (default 16kHz)
        :param mono: Convert to mono (default True)
        :return: Path to the extracted audio file
        """
        fmt = (format or 'wav').lower()
        if fmt not in ('wav', 'mp3'):
            raise ValueError("Unsupported format. Please use 'wav' or 'mp3'.")

        base, ext = os.path.splitext(output_path)
        if ext:
            out_file = os.path.abspath(output_path)
            out_fmt = ext.lstrip('.').lower()
            if out_fmt not in ('wav', 'mp3'):
                raise ValueError("If specifying extension in output_path, it must be .wav or .mp3")
        else:
            out_file = os.path.abspath(f"{output_path}.{fmt}")

        # ensure output dir exists
        out_dir = os.path.dirname(out_file)
        if out_dir and not os.path.exists(out_dir):
            os.makedirs(out_dir, exist_ok=True)

        # Build FFmpeg command
        cmd = [
            "ffmpeg",
            "-y",
            "-i", self.video_path,
        ]

        if mono:
            cmd += ["-ac", "1"]
        if sample_rate:
            cmd += ["-ar", str(sample_rate)]

        if fmt == "wav":
            cmd += ["-c:a", "pcm_s16le"]
        elif fmt == "mp3":
            cmd += ["-b:a", "192k"]

        cmd.append(out_file)

        # Run FFmpeg command and capture output
        try:
            subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except subprocess.CalledProcessError as e:
            raise RuntimeError(f"FFmpeg failed: {e.stderr.decode(errors='ignore') or e}") from e

        return out_file

    def preprocess_audio(self, input_file, output_file):
        """
        Normalize loudness using FFmpeg 
        """
        if not os.path.exists(input_file):
            raise FileNotFoundError(f"Input audio file not found: {input_file}")

        out_dir = os.path.dirname(os.path.abspath(output_file))
        if out_dir and not os.path.exists(out_dir):
            os.makedirs(out_dir, exist_ok=True)

        cmd = [
            "ffmpeg", "-y",
            "-i", input_file,
            "-af", "loudnorm=I=-16:LRA=11:TP=-1.5",
            "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le",
            output_file
        ]

        try:
            subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            print(f"Normalized audio saved to: {output_file}")
        except subprocess.CalledProcessError as e:
            print(f"FFmpeg normalization failed:\n{e.stderr.decode(errors='ignore')}")
            raise
        

if __name__ == "__main__":
    video_path = "demo_video.mp4"
    output_path = "extracted_audio"

    extractor = AudioExtractor(video_path)
    audio_file = extractor.extract_audio(output_path, format='wav')
    print(f"Audio saved to: {audio_file}")
    
    extractor.preprocess_audio(audio_file, "meeting.wav")
