"""Validate bounded JPEG samples from the browser's local video decoder."""
import base64
import binascii
import hashlib

from server.domain import ValidationError

MAX_FRAMES = 24


def validate_sampling(value, duration, cues):
    if not isinstance(value, dict) or value.get('mode') not in ('uniform', 'interval'):
        raise ValidationError('请选择均匀或固定间隔取样')
    start, end, limit = (value.get(key) for key in ('start', 'end', 'limit'))
    if (type(start) not in (int, float) or type(end) not in (int, float)
            or not 0 <= start < end <= duration):
        raise ValidationError('取样范围必须位于视频内，且结束晚于开始')
    if type(limit) is not int or not 1 <= len(cues) <= limit <= MAX_FRAMES:
        raise ValidationError('采样数量或上限无效')
    if any(not start <= cue['start'] < end for cue in cues):
        raise ValidationError('采样画面超出所选时间范围')
    sampling = {'mode': value['mode'], 'start': start, 'end': end, 'limit': limit}
    if value['mode'] == 'interval':
        interval = value.get('interval')
        if type(interval) not in (int, float) or not 0.001 <= interval <= 86400:
            raise ValidationError('固定取样间隔必须在 0.001 至 86400 秒之间')
        if any(abs(cue['start'] - (start + i * interval)) > 0.0011 for i, cue in enumerate(cues)):
            raise ValidationError('采样时间与所选间隔不一致')
        sampling['interval'] = interval
    return sampling


def parse_frames(items, duration):
    if type(duration) not in (int, float) or not 0 < duration <= 86400:
        raise ValidationError('视频时长必须在 24 小时内')
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_FRAMES:
        raise ValidationError(f'请提供 1 至 {MAX_FRAMES} 张视频采样画面')
    frames, cues, hashes = {}, [], []
    previous = -1
    for index, item in enumerate(items, 1):
        if not isinstance(item, dict):
            raise ValidationError('视频采样信息无效')
        at, encoded = item.get('time'), item.get('jpeg')
        if type(at) not in (int, float) or not 0 <= at < duration or at <= previous:
            raise ValidationError('采样时间须按顺序位于视频之内')
        if not isinstance(encoded, str) or len(encoded) > 1024 * 1024:
            raise ValidationError('单张画面超过大小限制')
        try:
            image = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error):
            raise ValidationError('画面数据编码无效') from None
        if not image.startswith(b'\xff\xd8\xff') or not image.endswith(b'\xff\xd9'):
            raise ValidationError('采样画面必须为 JPEG 图片')
        key = f'f{index:05d}'
        frames[key] = image
        cues.append({'id': key, 'start': at, 'end': at, 'text': f'视频采样画面 {index}', 'kind': 'frame'})
        hashes.append(hashlib.sha256(image).hexdigest())
        previous = at
    return frames, cues, hashes
