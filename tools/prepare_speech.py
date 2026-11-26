"""Prepare the pinned Windows x64 offline speech engine for source use or packaging."""
import hashlib
from pathlib import Path
import shutil
from urllib.request import Request, urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / '.tools' / 'asr-cache'
TARGET = ROOT / '.tools' / 'speech'
MODEL = 'ggml-base-q5_1.bin'
RELEASE = 'https://github.com/ggml-org/whisper.cpp/releases/download/b5907/whisper-bin-x64.zip'
LICENSE_HASH = '94f29bbed6a22c35b992c5c6ebf0e7c92f13b836b90f36f461c9cf2f0f1d010d'
FILES = [
    ('whisper-b5907.zip', RELEASE, 'ecca07b277d943e9b9f4712856a144b857271a6b333104e511e1988e80db582b'),
    (MODEL, 'https://huggingface.co/ggerganov/whisper.cpp/resolve/main/' + MODEL,
     '422f1ae452ade6f30a004d7e5c6a43195e4433bc370bf23fac9cc591f01a8898'),
    ('whisper-cpp-LICENSE.txt', 'https://raw.githubusercontent.com/ggml-org/whisper.cpp/b5907/LICENSE', LICENSE_HASH),
    ('ggml-LICENSE.txt', 'https://raw.githubusercontent.com/ggml-org/ggml/master/LICENSE', LICENSE_HASH),
    ('whisper-model-LICENSE.txt', 'https://raw.githubusercontent.com/openai/whisper/main/LICENSE',
     'b5d65a59060e68c4ff940e1eddfa6f94b2d68fdf58ed7f4dd57721c997e35e9d'),
]


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def prepare():
    CACHE.mkdir(parents=True, exist_ok=True)
    TARGET.mkdir(parents=True, exist_ok=True)
    for name, url, expected in FILES:
        dest = CACHE / name
        if not dest.is_file() or digest(dest) != expected:
            part = dest.with_suffix('.part')
            with urlopen(Request(url, headers={'User-Agent': 'Keji-speech-setup'}), timeout=120) as stream, part.open('wb') as out:
                shutil.copyfileobj(stream, out)
            if digest(part) != expected:
                raise ValueError(f'Checksum mismatch for {name}')
            part.replace(dest)
        if name.endswith('.zip'):
            with ZipFile(dest) as archive:
                for entry in archive.infolist():
                    leaf = Path(entry.filename).name
                    if leaf in ('whisper-cli.exe', 'whisper.dll') or (leaf.startswith('ggml') and leaf.endswith('.dll')):
                        with archive.open(entry) as src, (TARGET / leaf).open('wb') as out:
                            shutil.copyfileobj(src, out)
        else:
            shutil.copyfile(dest, TARGET / name)
    print('Windows offline transcription files verified.')


if __name__ == '__main__':
    prepare()
