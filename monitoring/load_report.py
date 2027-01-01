"""Render a portable SVG from a completed local load_test.py run."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
COLORS = {"hybrid": "#00796b", "adaptive": "#a24d14"}


def render(stages):
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1040" height="800" viewBox="0 0 1040 800">',
           '<rect width="1040" height="800" fill="#f6f7f2"/>',
           '<g font-family="Segoe UI,Arial,sans-serif" fill="#132e2d">']

    def label(x, y, value, size=15, weight=400, color="#132e2d", anchor="start"):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
                   f'fill="{color}" text-anchor="{anchor}">{value}</text>')

    label(40, 45, 'ATLAS   /   SEARCH ENGINEERING                                      LOCAL CPU     •     k6', 15, 700)
    label(40, 94, 'Search performance under load', 36, 700)
    for j, mode in enumerate(COLORS):
        label(774+j*110, 92, '● '+mode.title(), 16, 600, COLORS[mode])
    for x, key, title in [(40, 'p95_ms', 'Successful searches  /  p95 ms'),
                          (535, 'success_rps', 'Successful searches  /  second')]:
        label(x, 148, title, 19, 600)
        peak = max([s[key] or 0 for s in stages]+[1000 if key == 'p95_ms' else 1])
        for fraction in (0, .5, 1):
            y = 338 - fraction*149
            svg.append(f'<path d="M{x+55} {y}h390" stroke="#c7d4cc"/>')
            label(x+45, y+5, f'{peak*fraction:.1f}', 13, anchor='end')
        for i, vus in enumerate((1,4,8,16)):
            label(x+101+98*i, 363, f'{vus} VU', 14, anchor='middle')
            for j, mode in enumerate(COLORS):
                row = next((s for s in stages if s["mode"] == mode and s["vus"] == vus), None)
                if row and row[key] is not None:
                    h = 149*row[key]/peak
                    svg.append(f'<rect x="{x+74+98*i+28*j}" y="{338-h}" width="25" '
                               f'height="{h}" fill="{COLORS[mode]}"/>')
    cols = [42, 98, 205, 289, 365, 450, 547, 640, 735, 832, 918]
    for x, name in zip(cols, ['VU','Mode','Total','Failed','Hits','Scored','Fallback','p50 ms','p95 ms','p99 ms','OK / sec']):
        label(x, 415, name, 15, 700)
    for i, s in enumerate(stages):
        y = 450+i*32
        svg.append(f'<path d="M40 {y-23}h955" stroke="#d8dfd8"/>')
        for j, key in enumerate(('vus','mode','requests','failed','hit','scored','fallback','p50_ms','p95_ms','p99_ms','success_rps')):
            v = s.get(key, s['outcomes'].get(key, 0))
            if key == 'mode':
                v = v.title()
            label(cols[j], y, v if v is not None else '–', 16, 600 if j == 1 else 400,
                  COLORS[s['mode']] if j == 1 else '#132e2d')
    label(40, 730, '20 seconds per stage   /   250 ms pause per virtual user   /   6 queries across English, Kazakh and Russian', 15)
    label(40, 759, 'Client timings from one local run. Missing stages indicate an early stop. The server and k6 share the same CPU.', 14)
    return '\n'.join(svg+['</g></svg>'])


if __name__ == '__main__':
    for variant in ("direct", "redis"):
        source = HERE.parent / f'data/monitor/{variant}_results.json'
        if not source.exists():
            continue
        data = json.loads(source.read_text(encoding='utf8'))
        if data['variant'] != variant or len(data['stages']) != 8:
            raise ValueError(f"Check incomplete run: {variant}")
        (HERE/source.name).write_text(json.dumps(data, indent=2)+'\n', encoding='utf8')
        title = "FastAPI · Redis enabled" if variant == "redis" else "FastAPI · Cache disabled"
        svg = render(data['stages']).replace("Search performance under load", title)
        (HERE/source.with_suffix(".svg").name).write_text(svg, encoding="utf8")
