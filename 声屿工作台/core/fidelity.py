"""Candidate settings and exported audio review. Internal indices start at 0, reports at 1."""
TARGET = 90.0


def temperature(base, index):
    offsets = (0, .09, -.08, .04, -.13)
    return round(max(.3, min(1.3, base + offsets[index % len(offsets)])), 2)


def ready(take):
    return (take['voice'] is not None and take['voice'] >= TARGET
            and take['match'] >= .98 and take['quality'] >= .975)


def pool(attempts):
    top = max(t['quality'] for t in attempts)
    return [i for i, t in enumerate(attempts)
            if t['quality'] >= top - .012 and t['match'] >= .94 and t['voice'] is not None]


def select(attempts):
    good = [i for i, t in enumerate(attempts) if ready(t)]
    candidates = good or pool(attempts)
    if candidates:
        return max(candidates, key=lambda i: (attempts[i]['voice'], attempts[i]['quality']))
    return max(range(len(attempts)), key=lambda i: attempts[i]['quality'])


def eligible(take, old, score):
    # A better voice match cannot compensate for new omissions.
    return (take['match'] >= max(.94, old['match']) and take['voice'] is not None
            and take['quality'] >= old.get('quality', 0) - .012
            and (score is None or take['voice'] > score))


def review(report, planned):
    scores = [p['score'] for p in report['parts']]
    return [i for i in planned if scores[i] is None or scores[i] < TARGET]


def summary(report, count, rounds, reason):
    scores = [p['score'] for p in report['parts']] if report else [None] * count
    below = [i + 1 for i, v in enumerate(scores) if v is not None and v < TARGET]
    unrated = [i + 1 for i, v in enumerate(scores) if v is None]
    return dict(target=TARGET, rounds=rounds, reason=reason, below=below, unrated=unrated,
                reached=not below and not unrated)
