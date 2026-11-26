"""Provenance and source selection for immutable single and combined replays."""
import hashlib
import json
import re

from server.domain import ValidationError, text
from server.subtitles import MAX_CUES


def cue_modality(cue):
    return 'frame' if cue.get('kind') == 'frame' else 'subtitle'


def selected_modalities(cues, requested=None):
    available = {cue_modality(cue) for cue in cues}
    if requested is None:
        return sorted(available)
    if (not isinstance(requested, list) or not requested or
            any(not isinstance(value, str) or value not in available for value in requested)):
        raise ValidationError('请选择回放中实际存在的画面或字幕来源')
    return sorted(set(requested))


def combined_replay(db, body):
    if not isinstance(body, dict):
        raise ValidationError('请选择要合并的回放')
    selected = body.get('replayIds')
    if (not isinstance(selected, list) or any(not isinstance(value, str) or
            not re.fullmatch(r'[0-9a-f]{24}', value) for value in selected) or len(set(selected)) < 2):
        raise ValidationError('合并需要至少两条不同的已保存回放')
    course = text(body, 'courseId', 80)
    if not db.execute('SELECT 1 FROM courses WHERE id=?', (course,)).fetchone():
        raise ValidationError('请选择合并结果的所属课程')

    def read(replay_id):
        row = db.execute('SELECT data FROM replays WHERE id=?', (replay_id,)).fetchone()
        if row is None:
            raise KeyError('选中的原始回放不存在')
        return json.loads(row[0])

    originals = {}
    for replay_id in dict.fromkeys(selected):
        record = read(replay_id)
        if 'sourceRecords' in record:
            for source in record['sourceRecords']:
                if source['id'] not in originals:
                    originals[source['id']] = read(source['id'])
        else:
            originals[replay_id] = record

    identity = json.dumps(['combined', course, sorted(originals)])
    identifier = hashlib.sha256(identity.encode()).hexdigest()[:24]
    sources, cues = [], []
    counts = {'frame': 0, 'subtitle': 0}
    for original_id in sorted(originals):
        original = originals[original_id]
        if len(cues) + len(original['cues']) > MAX_CUES:
            raise ValidationError(f'合并的来源片段超过 {MAX_CUES} 条，请分组整理')
        sources.append({key: original[key] for key in ('id', 'title', 'courseId', 'filename')})
        for cue in original['cues']:
            kind = cue_modality(cue)
            counts[kind] += 1
            prefix = 'f' if kind == 'frame' else 'c'
            cues.append({**cue, 'id': f'{prefix}{counts[kind]:05d}', 'sourceReplayId': original['id'],
                         'sourceCueId': cue['id']})
    title = text(body, 'title', 200, optional=True) or f"联合整理 · {sources[0]['title'][:160]} 等 {len(sources)} 条回放"
    return {'id': identifier, 'courseId': course, 'title': title, 'filename': f'{len(sources)} 条原始回放',
            'sourceKind': 'combined', 'sourceRecords': sources, 'sourceUrl': '',
            'duration': max(r['duration'] for r in originals.values()), 'durationFromSubtitles': False, 'cues': cues}
