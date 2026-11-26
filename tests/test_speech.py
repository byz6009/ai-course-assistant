"""Speech input and the immutable subtitle attachment available to old video records."""
import base64
from contextlib import closing
from http.server import ThreadingHTTPServer
import io
import json
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import wave

from server.app import handler_for
from server.domain import ValidationError
from server.repository import CourseRepository
from server.replays import ReplayRepository, ReplayService
from server.speech import LocalSpeech, SpeechUnavailable


def wav_bytes(frames=16000, rate=16000, sample=32):
    output = io.BytesIO()
    with wave.open(output, 'wb') as wav:
        wav.setparams((1, 2, rate, 0, 'NONE', ''))
        wav.writeframes(sample.to_bytes(2, 'little', signed=True) * frames)
    return output.getvalue()


class SpeechTests(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.speech = LocalSpeech(self.root)

    def test_audio_format_length_and_language_checks(self):
        for data, lang in [(b'bad', 'zh'), (wav_bytes(rate=8000), 'zh'), (wav_bytes(), 'unknown'),
                           (wav_bytes(0), 'en'), (wav_bytes(960001), 'auto'), (wav_bytes()[:-1], 'zh')]:
            with self.subTest(size=len(data), lang=lang), self.assertRaises(ValidationError):
                self.speech.transcribe(data, lang)

    def test_silent_track_does_not_invent_captions_or_start_the_engine(self):
        with patch('server.speech.subprocess.run') as run:
            self.assertEqual(self.speech.transcribe(wav_bytes(sample=0), 'zh'), [])
            run.assert_not_called()

    def test_unavailable_engine_and_busy_slot(self):
        with patch.object(self.speech, 'paths', return_value=(None, None)):
            self.assertFalse(self.speech.status()['ready'])
            with self.assertRaisesRegex(SpeechUnavailable, '未就绪'):
                self.speech.transcribe(wav_bytes(), 'en')
        with patch.object(self.speech, 'paths', return_value=(self.root/'cli', self.root/'model')), self.speech.slot:
            with self.assertRaisesRegex(SpeechUnavailable, '正在识别'):
                self.speech.transcribe(wav_bytes(), 'auto')

    def test_srt_timing_nonspeech_and_temp_cleanup(self):
        def recognize(args, *, cwd, **options):
            self.assertIn('zh', args)
            self.assertTrue((Path(cwd)/'audio.wav').is_file())
            (Path(cwd)/'captions.srt').write_text(
                '1\n00:00:00,000 --> 00:00:00,200\n[BLANK_AUDIO]\n\n'
                '2\n00:00:00,250 --> 00:00:02,000\n听到的原话', encoding='utf-8')
            return CompletedProcess(args, 0)
        with patch.object(self.speech, 'paths', return_value=(self.root/'cli', self.root/'model')), \
                patch('server.speech.subprocess.run', side_effect=recognize):
            self.assertEqual(self.speech.transcribe(wav_bytes(), 'zh'),
                             [{'start': .25, 'end': 1, 'text': '听到的原话'}])
        self.assertEqual(list((self.root/'.runtime').iterdir()), [])

    def test_engine_failure_releases_slot_and_cleans_temp(self):
        with patch.object(self.speech, 'paths', return_value=(self.root/'cli', self.root/'model')), \
                patch('server.speech.subprocess.run', side_effect=OSError()):
            for _ in range(2):
                with self.assertRaisesRegex(SpeechUnavailable, '未能启动'):
                    self.speech.transcribe(wav_bytes(), 'zh')
        self.assertEqual(list((self.root/'.runtime').iterdir()), [])


class SpeechHttpTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        courses = CourseRepository(Path(folder.name)/'courses.sqlite3')
        courses.create_course({'id': 'demo', 'name': '演示'})
        self.repo = ReplayRepository(courses)
        service = ReplayService(self.repo)
        self.addCleanup(service.close)
        self.speech = LocalSpeech(folder.name)
        http = ThreadingHTTPServer(('127.0.0.1', 0), handler_for(courses, replay_service=service, speech=self.speech))
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        Thread(target=http.serve_forever, daemon=True).start()
        self.base = 'http://127.0.0.1:' + str(http.server_port)

    def call(self, path, data=None, **headers):
        if isinstance(data, dict):
            data = json.dumps(data).encode()
            headers['Content-Type'] = 'application/json'
        try:
            response = urlopen(Request(self.base + path, data, headers), timeout=5)
        except HTTPError as error:
            response = error
        with closing(response):
            return response.status, json.load(response)

    def test_audio_http_guards_and_status(self):
        path = '/api/speech/transcribe?language=zh'
        valid = {'Content-Type': 'audio/wav'}
        with patch.object(self.speech, 'paths', return_value=(None, None)):
            self.assertFalse(self.call('/api/speech')[1]['ready'])
            self.assertFalse(self.call('/api/capabilities')[1]['audioTranscription'])
            self.assertEqual(self.call(path, wav_bytes(sample=0), **valid), (200, {'cues': []}))
            self.assertEqual(self.call(path, wav_bytes(), **valid)[0], 503)
            self.assertEqual(self.call(path, b'bad', **valid)[0], 400)
            self.assertEqual(self.call(path, b'bad', **{'Content-Type': 'text/plain'})[0], 400)
            self.assertEqual(self.call(path, wav_bytes(), Origin='https://example.invalid', **valid)[0], 400)

    def test_old_frame_record_attachment_is_atomic_and_repeatable(self):
        jpeg = base64.b64encode(b'\xff\xd8\xff\xdbsource\xff\xd9').decode()
        record = self.repo.import_replay({'courseId': 'demo', 'title': '原回放', 'filename': 'old.mp4',
            'sourceKind': 'video', 'durationSeconds': 5, 'frames': [{'time': 2, 'jpeg': jpeg}],
            'sampling': {'mode': 'uniform', 'start': 1, 'end': 3, 'limit': 1}})
        original = record['id']
        path = '/api/replays/' + original + '/captions'
        invalid = {'filename': 'new.srt', 'content': '1\n00:00:03,100 --> 00:00:04,800\n选段外'}
        self.assertEqual(self.call(path, invalid)[0], 400)
        self.assertEqual(len(self.repo.list()), 1)
        valid = {'filename': 'new.srt', 'content': '1\n00:00:00,800 --> 00:00:02,000\n口述\n\n'
                 '2\n00:00:04,000 --> 00:00:05,000\n选段外'}
        status, attachment = self.call(path, valid)
        self.assertEqual(status, 201)
        self.assertEqual(self.call(path, valid), (200, {'id': attachment['id'], 'duplicate': True}))
        source = self.repo.get(original)
        self.assertEqual(len(source['cues']), 1)
        self.assertEqual(source['versions'], [])
        mixed = self.repo.get(attachment['id'])
        self.assertEqual(len(self.repo.list()), 3)
        self.assertEqual(len(mixed['cues']), 2)
        subtitle = next(c for c in mixed['cues'] if c.get('kind') != 'frame')
        self.assertEqual((subtitle['text'], subtitle['start'], subtitle['end']), ('口述', .8, 2))
        self.assertEqual(self.repo.frame(mixed['id'], 'f00001'), self.repo.frame(original, 'f00001'))
        self.assertEqual(self.call('/api/replays/' + mixed['id'] + '/captions', valid)[0], 400)
