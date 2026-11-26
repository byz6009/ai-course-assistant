"""Turn a bounded, browser-decoded PCM chunk into real timestamped local subtitles."""
from array import array
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import wave

from server.domain import ValidationError
from server.subtitles import parse_subtitles

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_RATE = 16000
CHUNK_SECONDS = 60
MAX_WAV_BYTES = SAMPLE_RATE * 2 * CHUNK_SECONDS + 4096
_LANGUAGES = {'auto', 'zh', 'en', 'ja', 'ko'}
_ASCII_MODEL = 'ggml-base-q5_1.bin'


class SpeechUnavailable(Exception):
    pass


class LocalSpeech:
    def __init__(self, root=ROOT):
        self.root = Path(root)
        self.slot = threading.BoundedSemaphore(1)

    def paths(self):
        # The release carries speech/. Source checkouts can use the build cache or a separately installed CLI.
        roots = (self.root / 'speech', self.root / '.tools' / 'speech')
        exe_name = 'whisper-cli.exe' if os.name == 'nt' else 'whisper-cli'
        cli = os.environ.get('KEJI_WHISPER_CLI') or next(
            (p / exe_name for p in roots if (p / exe_name).is_file()), None) or shutil.which('whisper-cli')
        model = os.environ.get('KEJI_WHISPER_MODEL') or next(
            (p / _ASCII_MODEL for p in roots if (p / _ASCII_MODEL).is_file()), None)
        return (Path(cli).resolve() if cli and Path(cli).is_file() else None,
                Path(model).resolve() if model and Path(model).is_file() else None)

    def status(self):
        cli, model = self.paths()
        return {'ready': bool(cli and model), 'engine': 'whisper.cpp', 'chunkSeconds': CHUNK_SECONDS}

    def transcribe(self, raw, language):
        if language not in _LANGUAGES:
            raise ValidationError('不支持所选语音语言')
        try:
            with wave.open(io.BytesIO(raw), 'rb') as wav:
                count = wav.getnframes()
                if ((wav.getnchannels(), wav.getsampwidth(), wav.getframerate(), wav.getcomptype()) !=
                        (1, 2, SAMPLE_RATE, 'NONE') or not 0 < count <= SAMPLE_RATE * CHUNK_SECONDS):
                    raise ValidationError('音频须为不超过 60 秒的 16 kHz 单声道 PCM')
                pcm = wav.readframes(count)
                if len(pcm) != count * 2:
                    raise ValidationError('音频数据不完整')
        except ValidationError:
            raise
        except (wave.Error, EOFError, ValueError) as error:
            raise ValidationError('无法读取 PCM 音频') from error
        samples = array('h', pcm)
        if sys.byteorder != 'little':
            samples.byteswap()
        if all(abs(sample) <= 2 for sample in samples):
            return []
        cli, model = self.paths()
        if not cli or not model:
            raise SpeechUnavailable('本机未就绪：请使用包含语音引擎和模型的完整运行包。')
        if not self.slot.acquire(blocking=False):
            raise SpeechUnavailable('本机正在识别另一段语音，请稍后重试。')
        try:
            runtime = self.root / '.runtime'
            runtime.mkdir(exist_ok=True)
            with tempfile.TemporaryDirectory(prefix='speech-', dir=runtime) as work:
                Path(work, 'audio.wav').write_bytes(raw)
                try:
                    model_arg = os.path.relpath(model, work)
                except ValueError:  # A separately configured Windows model can be on another drive.
                    model_arg = str(model)
                args = [str(cli), '-m', model_arg, '-f', 'audio.wav', '-l', language, '-t', '4',
                        '-osrt', '-of', 'captions']
                try:
                    completed = subprocess.run(args, cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                               stderr=subprocess.DEVNULL, timeout=240, check=False,
                                               creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                except (subprocess.TimeoutExpired, OSError) as error:
                    raise SpeechUnavailable('本机语音引擎超时或未能启动，请检查安装或缩短选段。') from error
                output = Path(work, 'captions.srt')
                if completed.returncode or not output.is_file():
                    raise SpeechUnavailable('本机语音引擎没有完成识别，请检查模型和引擎版本。')
                content = output.read_text(encoding='utf-8-sig').strip()
                if not content:
                    return []
                cues = parse_subtitles(content, 'captions.srt')
                duration = count / SAMPLE_RATE
                markers = {'[blank_audio]', '[silence]', '(silence)', '[music]', '(music)'}
                return [{'start': cue['start'], 'end': min(cue['end'], duration), 'text': cue['text']}
                        for cue in cues if cue['start'] < duration and cue['text'].strip().lower() not in markers]
        finally:
            self.slot.release()
