"""Publish a small bootstrap plus immutable, lossless on-demand data assets.

The verified terminal.html is unchanged and remains the full offline/recovery
snapshot. This is a delivery transform, never a financial-data transformation.
"""
from __future__ import annotations
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import shutil

VERSION = 1
KEEP_GENERATIONS = 3
HEAVY = {'research', 'intelligence', 'valuationHistory', 'businessSummary'}


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')


def extract(html):
    m = re.search(r'window\.MT_DATA\s*=\s*', html)
    if not m:
        raise ValueError('Snapshot marker not found')
    data, length = json.JSONDecoder().raw_decode(html[m.end():])
    if data.get('_deferred'):
        raise ValueError('Expected the full verified snapshot, not an already split page')
    return data, m.end(), m.end()+length


def summary(record):
    result = {k: v for k, v in record.items() if k not in HEAVY}
    if isinstance(result.get('annual'), list):
        result['annual'] = [{k: v for k, v in row.items() if k != 'provenance'} for row in result['annual']]
    return result


def publish(html_path, output, cache_dir=None):
    html_path, output = Path(html_path), Path(output)
    html_bytes = html_path.read_bytes()
    html = html_bytes.decode('utf-8')
    data, start, end = extract(html)
    boot = dict(data)
    generation = hashlib.sha256(encode(data)).hexdigest()
    manifest = {'version': VERSION, 'generation': generation, 'history': {}, 'companies': {},
                'initialCompanies': [], 'snapshot': {'url': 'terminal-full.html',
                'sha256': hashlib.sha256(html_bytes).hexdigest()},
                'counts': {'history': len(data.get('history', [])),
                           'company_history': len(data.get('company_history', [])),
                           'companies': len(data.get('companies', [])),
                           'companyProfiles': len(data.get('companyProfiles', []))}}
    output.mkdir(parents=True, exist_ok=True)
    assets = output/'data';assets.mkdir(exist_ok=True)
    cache = Path(cache_dir) if cache_dir else None
    if cache:
        (cache/'data').mkdir(parents=True, exist_ok=True)
    current = set()

    def asset(value):
        blob = encode(value)
        digest = hashlib.sha256(blob).hexdigest()
        name = digest+'.json';current.add(name)
        (assets/name).write_bytes(blob)
        if cache:
            (cache/'data'/name).write_bytes(blob)
        return {'url': 'data/'+name, 'sha256': digest, 'bytes': len(blob)}

    # Keep an exact recent window for initial quote/overview consumers. Detailed
    # views load the complete original series before being painted.
    by_symbol = {}
    for row in data.get('history', []):
        by_symbol.setdefault(row['symbol'], []).append(row)
    recent = []
    for symbol, rows in by_symbol.items():
        manifest['history'][symbol] = asset({'kind': 'history', 'symbol': symbol, 'rows': rows})
        last = max(row['date'] for row in rows)
        cutoff = (dt.date.fromisoformat(last)-dt.timedelta(days=400)).isoformat()
        recent.extend(r for r in rows if r['date'] >= cutoff)
    # Preserve the source ordering, including unusual or sparse histories.
    dates = {(r['symbol'], r['date']) for r in recent}
    boot['history'] = [r for r in data.get('history', []) if (r['symbol'],r['date']) in dates]
    boot['company_history'] = []
    histories = {}
    for row in data.get('company_history', []):
        histories.setdefault(row['symbol'], []).append(row)
    companies = {c['symbol']: c for c in data.get('companies', [])}
    profiles = {c['symbol']: c for c in data.get('companyProfiles', [])}
    for symbol in sorted(companies.keys() | profiles.keys() | histories.keys()):
        manifest['companies'][symbol] = asset({'kind': 'company', 'symbol': symbol,
            'company': companies.get(symbol), 'profile': profiles.get(symbol),
            'history': histories.get(symbol, [])})
    # Shell is the existing initial research selection. Keep its complete
    # sourced inputs so eager legacy setup cannot initialise a model from gaps.
    initial = {'SHEL.L'} & companies.keys()
    manifest['initialCompanies'] = sorted(initial)
    boot['companies'] = [c if c['symbol'] in initial else summary(c) for c in data.get('companies', [])]
    boot['companyProfiles'] = [summary(c) for c in data.get('companyProfiles', [])]
    tracker = data.get('etfTracker')
    if isinstance(tracker, dict):
        boot['etfTracker'] = dict(tracker)
        manifest['etfHistory'] = asset({'kind': 'etfHistory', 'rows': tracker.get('history', [])})
        boot['etfTracker']['history'] = []
    boot['_deferred'] = manifest
    # Keep recently referenced immutable assets so open older pages survive the
    # next publications. Never retain synthetic data in the production cache.
    generations = []
    if cache:
        prior = cache/'generations.json'
        if prior.exists():
            generations = json.loads(prior.read_text('utf-8'))
        generations = [g for g in generations if g['generation'] != generation]
        generations.append({'generation': generation, 'assets': sorted(current)})
        generations = generations[-KEEP_GENERATIONS:]
        retained = set().union(*(set(g['assets']) for g in generations))
        for file in (cache/'data').glob('*.json'):
            if file.name in retained:
                if not (assets/file.name).exists():shutil.copyfile(file, assets/file.name)
            else:file.unlink()
        prior.write_bytes(encode(generations))
    # A reused output directory must not grow indefinitely.
    allowed = set(p.name for p in (cache/'data').glob('*.json')) if cache else current
    for file in assets.glob('*.json'):
        if file.name not in allowed:file.unlink()
    page = html[:start]+encode(boot).decode().replace('</', '<\\/')+html[end:]
    (output/'index.html').write_text(page, 'utf-8')
    shutil.copyfile(html_path, output/'terminal-full.html')
    report = {'generatedAt': data.get('generatedAt'), 'generation': generation,
              'fullHtmlBytes': len(html_bytes), 'initialHtmlBytes': len(page.encode()),
              'currentAssetBytes': sum((assets/n).stat().st_size for n in current),
              'currentAssets': len(current), 'retainedGenerations': len(generations)}
    (output/'delivery.json').write_bytes(encode(report))
    return report


if __name__ == '__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('html');p.add_argument('output');p.add_argument('--cache')
    a=p.parse_args();print(json.dumps(publish(a.html,a.output,a.cache),indent=2))
