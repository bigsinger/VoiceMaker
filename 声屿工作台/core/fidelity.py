"""Compare a finite set of readings, keeping text quality first."""


def temperature(base, index):
    offsets = (0, .09, -.08, .04, -.13)
    return round(max(.3, min(1.3, base + offsets[index % len(offsets)])), 2)


def pool(attempts):
    top = max(t['quality'] for t in attempts)
    return [i for i, t in enumerate(attempts)
            if t['quality'] >= top - .012 and t['match'] >= .94 and t['voice'] is not None]


def select(attempts):
    candidates = pool(attempts)
    if candidates:
        return max(candidates, key=lambda i: (attempts[i]['voice'], attempts[i]['quality']))
    return max(range(len(attempts)), key=lambda i: attempts[i]['quality'])
