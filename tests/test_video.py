import base64
from contextlib import closing
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from server.domain import ValidationError
from server.repository import CourseRepository
from server.replays import ConflictError, ReplayRepository, ReplayService
from server.subtitles import parse_replay
from server.summarizers import GenerationError, OpenAICompatibleSummarizer, validate_summary


class VideoReplayTests(unittest.TestCase):
    def setUp(self):
        self.image = b'\xff\xd8\xff\xdbtest\xff\xd9'
        self.frame = {'time': 1.625, 'jpeg': base64.b64encode(self.image).decode()}
        self.body = {'courseId': 'demo', 'title': '演示', 'filename': 'demo.mp4',
                     'sourceKind': 'video', 'durationSeconds': 3, 'frames': [self.frame]}

    def test_invalid_samples(self):
        for frames in ([], [self.frame] * 13, [self.frame] * 2, [dict(self.frame, time=-0.1)],
                       [dict(self.frame, time=3)], [dict(self.frame, jpeg='not-an-image')]):
            with self.subTest(frames=frames), self.assertRaises(ValidationError):
                parse_replay(dict(self.body, frames=frames))

    def test_visual_and_caption_evidence_survives_retry_and_edit(self):
        body = dict(self.body, captionFilename='sample.srt', content='1\n00:00:01,000 --> 00:00:02,000\n一句话')
        with tempfile.TemporaryDirectory() as folder:
            courses = CourseRepository(Path(folder) / 'db.sqlite')
            courses.create_course({'id': 'demo', 'name': '示例'})
            repo = ReplayRepository(courses)
            service = ReplayService(repo)
            self.addCleanup(service.close)
            key = repo.import_replay(body)['id']
            self.assertTrue(repo.import_replay(body)['duplicate'])
            self.assertNotEqual(key, repo.import_replay(self.body)['id'])
            self.assertEqual(repo.frame(key, 'f00001'), self.image)
            with self.assertRaises(ValidationError):
                service.submit(key, 'local')
            result = {'chapters': [{'title': '演示', 'summary': '观察结果', 'cueIds': ['c00001','f00001']}]}
            provider = OpenAICompatibleSummarizer('http://localhost/v1', '', 'vision')
            replay = repo.get(key)
            self.assertNotIn('_frames', replay)
            replay['_frames'] = {'f00001': self.image}
            with patch.object(provider, '_request', return_value={'choices':[{'message':{'content':json.dumps(result)}}]}) as call:
                self.assertEqual(provider.summarize(replay), result)
            parts = call.call_args.args[1]['messages'][1]['content']
            self.assertIn('一句话', parts[0]['text'])
            self.assertIn('1.625', parts[0]['text'])
            self.assertEqual([p['image_url']['url'] for p in parts if p['type'] == 'image_url'],
                             ['data:image/jpeg;base64,'+self.frame['jpeg']])
            saved = repo.save_result(key, result, 'ai')
            self.assertEqual(saved['chapters'][0]['citations'][1]['start'], 1.625)
            for ids in (['f99999'], ['c00001']):
                with self.assertRaises(ValidationError):
                    repo.save_result(key, {'chapters':[dict(result['chapters'][0], cueIds=ids)]}, 'ai')
            self.assertEqual(len(repo.get(key)['versions']), 1)
            self.assertEqual(repo.tasks(), [])

    def test_sampling_range_filters_subtitles_without_retiming_their_evidence(self):
        captions = ('1\n00:00:00,000 --> 00:00:01,000\n范围之前\n\n'
                    '2\n00:00:00,750 --> 00:00:01,500\n跨越起点\n\n'
                    '3\n00:00:02,000 --> 00:00:03,000\n范围之后')
        config = {'mode': 'uniform', 'start': 1, 'end': 2, 'limit': 1}
        body = dict(self.body, sampling=config, content=captions, captionFilename='part.srt')
        replay = parse_replay(body)
        self.assertEqual(replay['sampling'], config)
        self.assertEqual([(cue['id'], cue['start']) for cue in replay['cues']], [('c00002', .75), ('f00001', 1.625)])
        for change in [{'start': -1}, {'start': 2}, {'end': 4}, {'end': 1.625}, {'limit': 25},
                       {'limit': False}, {'mode': 'interval', 'interval': 0}, {'mode': 'interval', 'interval': 1}]:
            with self.subTest(change=change), self.assertRaises(ValidationError):
                parse_replay(dict(body, sampling=dict(config, **change)))
        with self.assertRaisesRegex(ValidationError, '没有重叠字幕'):
            parse_replay(dict(body, content='1\n00:00:00,000 --> 00:00:00,500\n不在选段'))

    def test_frame_cap_and_legacy_import(self):
        frames = [dict(self.frame, time=i) for i in range(24)]
        self.assertEqual(len(parse_replay(dict(self.body, durationSeconds=25, frames=frames))['cues']), 24)
        with self.assertRaises(ValidationError):
            parse_replay(dict(self.body, durationSeconds=26, frames=frames + [dict(self.frame, time=24)]))
        self.assertNotIn('sampling', parse_replay(self.body))

    def test_merge_preserves_originals_and_flattens_nested_repeats(self):
        with tempfile.TemporaryDirectory() as folder:
            courses = CourseRepository(Path(folder) / 'db.sqlite')
            for key in ('demo', 'other'):
                courses.create_course({'id': key, 'name': key})
            repo = ReplayRepository(courses)
            visual = repo.import_replay(self.body)['id']
            captions = repo.import_replay({'title': '说明', 'filename': 'a.srt', 'courseId': 'other',
                                           'content': '1\n00:00:01,625 --> 00:00:02,000\n文字证据'})['id']
            def merge(*ids):
                return repo.merge({'replayIds': list(ids), 'courseId': 'demo'})
            merged = merge(visual, captions)['id']
            self.assertEqual(merge(captions, visual, visual), {'id': merged, 'duplicate': True})
            self.assertEqual(merge(merged, visual), {'id': merged, 'duplicate': True})
            replay = repo.get(merged)
            self.assertEqual({r['id'] for r in replay['sourceRecords']}, {visual, captions})
            self.assertEqual(len(replay['cues']), 2)
            self.assertEqual({cue['start'] for cue in replay['cues']}, {1.625})
            self.assertEqual(repo.model_frames(replay), {'f00001': self.image})
            self.assertEqual(repo.frame(merged, 'f00001'), self.image)
            with self.assertRaises(KeyError):
                repo.frame(merged, 'f99999')
            self.assertEqual(repo.get(visual)['versions'], [])
            with self.assertRaises(ValidationError):
                merge(visual, visual)
            with self.assertRaises(KeyError):
                merge(visual, '0' * 24)
            self.assertEqual(len(repo.list()), 3)

    def test_dedup_merges_equivalent_evidence_and_keeps_distinct_conclusions(self):
        cues = [{'id': 'f00001', 'start': 5, 'end': 5, 'text': '图', 'kind': 'frame'},
                {'id': 'c00001', 'start': 4, 'end': 6, 'text': '字'}]
        entries = [
            {'pointKey': '预览采样', 'title': '取样', 'summary': '预览有两张图。', 'cueIds': ['f00001']},
            {'pointKey': '预览采样', 'title': '画面预览', 'summary': '预览有两张图。可以逐张核对时间。', 'cueIds': ['c00001']},
            {'title': '取样', 'summary': '上限为十二张。', 'cueIds': ['c00001']},
            {'title': '采样上限', 'summary': '上限为十二张', 'cueIds': ['f00001']},
            {'title': '取样', 'summary': '上限为二十四张。', 'cueIds': ['f00001']}]
        result = validate_summary({'chapters': entries}, cues, deduplicate=True)['chapters']
        self.assertEqual(len(result), 3)
        self.assertEqual(result[0]['cueIds'], ['c00001', 'f00001'])
        self.assertEqual(result[0]['summary'], '预览有两张图。\n可以逐张核对时间。')
        self.assertEqual(result[1]['cueIds'], ['c00001', 'f00001'])
        self.assertEqual(result[2]['summary'], '上限为二十四张。')
        invalid = dict(entries[1], cueIds=['f99999'])
        with self.assertRaises(ValidationError):
            validate_summary({'chapters': [entries[0], invalid]}, cues, deduplicate=True)

    def test_selected_sources_only_and_historical_edits_keep_their_scope(self):
        with tempfile.TemporaryDirectory() as folder:
            courses = CourseRepository(Path(folder) / 'db.sqlite')
            courses.create_course({'id': 'demo', 'name': '示例'})
            repo = ReplayRepository(courses)
            rid = repo.import_replay(dict(self.body, captionFilename='a.srt',
                                         content='1\n00:00:00,000 --> 00:00:02,000\n原文'))['id']
            chapter = {'title': '结论', 'summary': '可复核', 'cueIds': ['c00001']}
            saved = repo.save_result(rid, {'chapters': [chapter]}, 'local', modalities=['subtitle'])
            self.assertEqual(saved['modalities'], ['subtitle'])
            visual = {'chapters': [dict(chapter, cueIds=['f00001'])]}
            with self.assertRaises(ValidationError):
                repo.save_result(rid, visual, 'manual', expected_version=1)
            with self.assertRaises(ValidationError):
                repo.save_result(rid, visual, 'ai', modalities=[])
            repo.save_result(rid, visual, 'ai', modalities=['frame'])
            with self.assertRaises(ConflictError):
                repo.save_result(rid, {'chapters': [chapter]}, 'manual', expected_version=1)
            repo.create_job(rid, 'ai', 10, ['frame'])
            with self.assertRaises(ConflictError):
                repo.create_job(rid, 'ai', 10, ['subtitle'])
            self.assertEqual(repo.version(rid, 1), saved)

    def test_prompt_writes_study_notes_in_all_three_modes(self):
        captions = '1\n00:00:00,000 --> 00:00:02,000\n本段独有的讲解'
        inputs = {
            'subtitle': parse_replay({'courseId': 'demo', 'title': '讲解', 'filename': 'demo.srt', 'content': captions}),
            'frame': parse_replay(self.body),
            'joint': parse_replay(dict(self.body, captionFilename='demo.srt', content=captions)),
        }
        provider = OpenAICompatibleSummarizer('http://localhost/v1', '', 'model')
        for mode, replay in inputs.items():
            with self.subTest(mode=mode), patch.object(provider, '_request', return_value={
                    'choices': [{'message': {'content': '{}'}}]}) as call:
                provider.summarize(replay)
                system, user = call.call_args.args[1]['messages']
                self.assertEqual((system['role'], user['role']), ('system', 'user'))
                prompt = system['content']
                self.assertIn('独立复习', prompt)
                self.assertIn('来源归属只写在引用字段中', prompt)
                self.assertIn('合并重复表述', prompt)
                self.assertIn('预期与实际', prompt)
                self.assertIn('不为凑数拆条', prompt)
                self.assertNotIn('"summary":"观察结果"', prompt)
                self.assertNotIn('本段独有的讲解', prompt)
                self.assertEqual('frameIds' in prompt, mode != 'subtitle')
                self.assertEqual('f00001' in prompt, mode != 'subtitle')
                entries = user['content'] if mode == 'subtitle' else user['content'][0]['text']
                self.assertEqual('本段独有的讲解' in entries, mode != 'frame')

    def test_identical_images_sent_once_with_every_original_id(self):
        replay = parse_replay(dict(self.body, frames=[self.frame, dict(self.frame, time=2)]))
        provider = OpenAICompatibleSummarizer('http://localhost/v1', '', 'vision')
        with patch.object(provider, '_request', return_value={'choices': [{'message': {'content': '{}'}}]}) as call:
            provider.summarize(replay)
        system, user = call.call_args.args[1]['messages']
        self.assertIn('f00001, f00002', system['content'])
        parts = user['content']
        self.assertEqual(sum(p['type'] == 'image_url' for p in parts), 1)
        self.assertIn('f00001, f00002', parts[1]['text'])
        self.assertIn('frameIds', parts[-1]['text'])

    def test_model_frame_field_resolves_only_selected_images_and_keeps_subtitle_only_points(self):
        replay = parse_replay(dict(self.body, captionFilename='demo.srt',
                                   content='1\n00:00:00,000 --> 00:00:02,000\n一次操作'))
        provider = OpenAICompatibleSummarizer('http://localhost/v1', '', 'vision')
        def generate(chapters):
            reply = {'choices': [{'message': {'content': json.dumps({'chapters': chapters})}}]}
            with patch.object(provider, '_request', return_value=reply):
                return provider.summarize(replay)
        point = {'title': '一次操作', 'summary': '操作结果', 'cueIds': ['c00001']}
        notes = generate([dict(point, frameIds=['f00001']), dict(point, frameIds=[]),
                          dict(point, cueIds=[], frameIds=['f00001'])])
        validated = validate_summary(notes, replay['cues'])
        self.assertEqual([p['cueIds'] for p in validated['chapters']],
                         [['c00001', 'f00001'], ['c00001'], ['f00001']])
        for invalid in (['f99999'], ['c00001'], 'f00001', [None]):
            with self.subTest(invalid=invalid), self.assertRaises(GenerationError):
                generate([dict(point, frameIds=invalid)])

    def test_existing_database_upgrade_retains_old_summary_and_job(self):
        with tempfile.TemporaryDirectory() as folder:
            courses = CourseRepository(Path(folder) / 'old.sqlite')
            courses.create_course({'id': 'demo', 'name': '原课程'})
            with closing(courses.connect()) as db, db:
                db.execute('''CREATE TABLE replay_jobs (id TEXT PRIMARY KEY, replay_id TEXT, provider TEXT,
                           status TEXT, error TEXT, error_code TEXT, result_version INTEGER, created_at TEXT, updated_at TEXT)''')
            repo = ReplayRepository(courses)
            rid = repo.import_replay(self.body)['id']
            old = validate_summary({'chapters': [{'title': '旧标题', 'summary': '旧内容', 'cueIds': ['f00001']}]},
                                   repo.get(rid)['cues'])
            with closing(courses.connect()) as db, db:
                db.execute('INSERT INTO replay_versions VALUES (?,?,?,?,?)', (rid, 1, json.dumps(old), 'ai', '2026-11-19'))
                db.execute('INSERT INTO replay_jobs (id,replay_id,provider,status,result_version) VALUES (?,?,?,?,?)',
                           ('old', rid, 'ai', 'succeeded', 1))
            reopened = ReplayRepository(courses)
            self.assertIsNone(reopened.job('old')['modalities'])
            self.assertEqual(reopened.get(rid)['result']['chapters'], old['chapters'])
            edited = reopened.save_result(rid, old, 'manual', expected_version=1)
            self.assertEqual(edited['modalities'], ['frame'])
            self.assertEqual(reopened.frame(rid, 'f00001'), self.image)
            self.assertNotIn('modalities', reopened.version(rid, 1))
