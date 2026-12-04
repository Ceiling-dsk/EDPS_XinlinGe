"""Restore and pack the immutable, public Radar editions for GitHub Pages."""
import argparse
from datetime import date, datetime
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import secrets
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from update_radar import DATA_DIR, TIMEZONE, RadarError, atomic_json, paper_keys, validate_edition

PUBLIC = 'https://ceiling-dsk.github.io/EDPS_XinlinGe/data/radar/'
BUNDLE = 'archive.json.gz'
MAX_COMPRESSED = 32 * 1024 * 1024
MAX_JSON = 128 * 1024 * 1024
# Reviewed editorial correction to the first edition, from its published Chinese
# text to its English translation. Every other version must match exactly.
FIRST_EDITION = '2026-12-04'
CHINESE_SEED_DIGEST = '2244c88f576a5556dc83ffa31a7e0ee2648799289ee1fc3eb271999fc6af8451'
ENGLISH_SEED_DIGEST = 'e656932a9edb3594f0d07789b1959957d60407616ae6da135465912d65f76e08'


def require(condition, message):
    if not condition:
        raise RadarError(message)


def checked_date(value):
    require(isinstance(value, str) and re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value), 'Invalid edition date')
    day = date.fromisoformat(value)
    require(day <= datetime.now(ZoneInfo(TIMEZONE)).date(), 'Future edition in archive')
    return day.isoformat()


def check_editions(editions):
    require(isinstance(editions, dict) and editions, 'No editions to publish')
    used = set()
    for day, edition in editions.items():
        require(checked_date(day) == edition['date'], 'Edition date disagrees with its key')
        validate_edition(edition)
        for paper in edition['papers']:
            keys = paper_keys(paper)
            require(not (keys & used), f'Repeated paper in archive on {day}')
            used.update(keys)


def make_index(editions):
    days = sorted(editions, reverse=True)
    return {'schema_version': 1, 'timezone': TIMEZONE, 'latest': days[0],
            'editions': [{'date': day, 'count': 5} for day in days]}


def index_days(index):
    rows = index['editions']
    days = [checked_date(row['date']) for row in rows]
    expected = make_index(days) if days else {}
    require(len(days) == len(set(days)) and days and all(index.get(k) == v for k, v in expected.items()),
            'Malformed, inconsistent, or empty public index')
    return set(days)


def read_local(directory):
    index = json.loads((directory / 'index.json').read_bytes())
    days = index_days(index)
    files = {p.stem for p in directory.glob('????-??-??.json')}
    require(days == files, 'Checkout index and edition files disagree')
    editions = {day: json.loads((directory / (day + '.json')).read_bytes()) for day in days}
    check_editions(editions)
    return editions


def fetch_public(filename, max_size):
    # Always revalidate, including after a deployment on the same day.
    url = PUBLIC + filename + '?radar_run=' + secrets.token_hex(12)
    request = Request(url, headers={'Cache-Control': 'no-cache', 'User-Agent': 'XinlinGe-ResearchRadar/1.0'})
    try:
        with urlopen(request, timeout=45) as response:
            require(response.geturl() == url, 'Unexpected public archive redirect')
            data = response.read(max_size + 1)
    except HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    require(len(data) <= max_size, 'Public archive exceeds size limit')
    return data


def edition_digest(edition):
    canonical = json.dumps(edition, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    return hashlib.sha256(canonical).hexdigest()


def verify_overlap(day, published, checkout):
    if published == checkout:
        return
    require(day == FIRST_EDITION and edition_digest(published) == CHINESE_SEED_DIGEST
            and edition_digest(checkout) == ENGLISH_SEED_DIGEST,
            f'Published edition differs from checkout on {day}')


def restore(directory, fetch=fetch_public):
    local = read_local(directory)
    public_index = fetch('index.json', 8 * 1024 * 1024)
    require(public_index is not None, 'Public index missing; cannot verify history')
    index = json.loads(public_index)
    days = index_days(index)
    packed = fetch(BUNDLE, MAX_COMPRESSED)
    if packed is None:
        require('archive_sha256' not in index and days <= local.keys(), 'Published history is missing its backup')
        # Legacy sites have only the index and daily files. Verify every seed before first deployment.
        for day in days:
            remote = fetch(day + '.json', 1024 * 1024)
            require(remote is not None, f'Published edition missing on {day}')
            verify_overlap(day, json.loads(remote), local[day])
        return
    require(hashlib.sha256(packed).hexdigest() == index.get('archive_sha256'), 'Index and archive checksum disagree')
    with gzip.GzipFile(fileobj=io.BytesIO(packed)) as stream:
        raw = stream.read(MAX_JSON + 1)
    require(len(raw) <= MAX_JSON, 'Expanded archive exceeds limit')
    bundle = json.loads(raw)
    require(bundle.get('schema_version') == 1, 'Unsupported archive schema')
    public = bundle['editions']
    check_editions(public)
    require(days == public.keys(), 'Public index and archive have different dates')
    for day in local.keys() & public.keys():
        verify_overlap(day, public[day], local[day])
    combined = {**public, **local}
    check_editions(combined)
    for day in public.keys() - local.keys():
        atomic_json(directory / (day + '.json'), public[day])
    atomic_json(directory / 'index.json', make_index(combined))


def pack(directory):
    editions = read_local(directory)
    raw = json.dumps({'schema_version': 1, 'editions': editions}, ensure_ascii=False,
                     sort_keys=True, separators=(',', ':')).encode()
    require(len(raw) <= MAX_JSON, 'Archive exceeds read limit')
    packed = gzip.compress(raw, mtime=0)
    require(len(packed) <= MAX_COMPRESSED, 'Compressed archive exceeds read limit')
    (directory / BUNDLE).write_bytes(packed)
    index = make_index(editions)
    index['archive_sha256'] = hashlib.sha256(packed).hexdigest()
    atomic_json(directory / 'index.json', index)
    print('Packed', len(editions), 'editions through', index['latest'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('restore', 'pack'))
    parser.add_argument('--data-dir', type=Path, default=DATA_DIR)
    args = parser.parse_args()
    (restore if args.action == 'restore' else pack)(args.data_dir)
