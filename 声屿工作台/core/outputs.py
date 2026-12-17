"""Export choices, legacy file discovery and sample-aligned SRT captions."""
FORMATS = {'mp3': ('mp3',), 'wav': ('wav',), 'flac': ('flac',), 'both': ('wav', 'mp3')}
FILES = {'mp3': '成品.mp3', 'wav': '成品.wav', 'flac': '成品.flac', 'srt': '字幕.srt', 'json': '记录.json'}
MIME = {'mp3': 'audio/mpeg', 'wav': 'audio/wav', 'flac': 'audio/flac',
        'srt': 'text/plain; charset=utf-8', 'json': 'application/json'}
PRIORITIES = {'similarity': '相似度优先', 'original': '原声优先', 'speed': '速度优先'}


def settings(o, engine, profile):
    # Old clients sent only the "fidelity" checkbox.
    priority = o.get('priority', 'similarity' if o.get('fidelity', True) else 'speed')
    if o.get('mode') == 'refine':
        priority = 'similarity'
    if priority not in PRIORITIES or type(o.get('fidelity', True)) is not bool:
        raise ValueError('请选择有效的生成策略')
    fmt = o.get('format', 'mp3')
    bitrate = o.get('bitrate', 128)
    subs = o.get('subtitles', False)
    if fmt not in FORMATS or bitrate not in (96, 128, 160) or type(subs) is not bool:
        raise ValueError('请检查格式、码率和字幕设置')
    requested = o.get('takes', 0)
    if type(requested) is not int or not 0 <= requested <= 5:
        raise ValueError('候选数量超出范围')
    design = engine == 'V' and not o.get('ids') and not o.get('count')
    fidelity = not design and priority != 'speed'
    continuous = fidelity and priority == 'similarity' and not requested
    takes = requested or (profile['takes'] if priority == 'original' and not design else 1)
    return dict(priority=priority, fidelity=fidelity, untilTarget=continuous,
                takes=1 if priority == 'speed' else takes, requestedTakes=requested,
                format=fmt, bitrate=int(bitrate), subtitles=subs)


def files(folder):
    return [ext for ext, name in FILES.items() if (folder / name).is_file()]


def audio(folder):
    for ext in ('wav', 'flac', 'mp3'):
        path = folder / FILES[ext]
        if path.is_file():
            return path
    raise ValueError('未找到成品音频，请检查生成目录')


def encoder(ext, bitrate):
    return {'mp3': ['-c:a', 'libmp3lame', '-b:a', str(bitrate) + 'k'],
            'wav': ['-c:a', 'pcm_s24le'], 'flac': ['-c:a', 'flac', '-sample_fmt', 's32']}[ext]


def subtitles(parts, sample_rate):
    def stamp(n):
        ms = round(n * 1000 / sample_rate)
        return '%02d:%02d:%02d,%03d' % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)
    cues = []
    for i, part in enumerate(parts, 1):
        start = part['sample']
        end = start + part['length']
        cues.append('%d\n%s --> %s\n%s\n' % (i, stamp(start), stamp(end), part['text']))
    return '\n'.join(cues)


def duration(seconds):
    if seconds is None:
        return '—'
    n = max(0, float(seconds))
    if n < 60:
        return f'{min(59.99, round(n, 2)):g} 秒'
    minutes, seconds = divmod(int(n), 60)
    hours, minutes = divmod(minutes, 60)
    return ' '.join(f'{count} {unit}' for count, unit in
                    [(hours, '小时'), (minutes, '分钟'), (seconds, '秒')] if count)
