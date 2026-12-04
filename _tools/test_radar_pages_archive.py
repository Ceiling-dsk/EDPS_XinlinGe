import copy
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import radar_pages_archive as archive


class PublishedHistoryTest(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.directory = Path(scratch.name)
        self.seed_dir = self.directory / 'seed'
        self.seed_dir.mkdir()
        sample = json.loads((archive.DATA_DIR / '2026-12-04.json').read_bytes())
        self.first = sample['date']
        self.second = '2026-12-03'
        self.later_edition = copy.deepcopy(sample)
        self.later_edition['date'] = self.second
        for i, paper in enumerate(self.later_edition['papers']):
            paper.update(id=f'next-{i}', title=f'Later study number {i}', doi=f'10.1234/test-{i}',
                         url=f'https://example.org/study/{i}')
        archive.atomic_json(self.seed_dir / f'{self.first}.json', sample)
        archive.atomic_json(self.seed_dir / 'index.json', archive.make_index([self.first]))
        self.repository = self.directory / 'checkout'
        shutil.copytree(self.seed_dir, self.repository)

    def fetch(self, filename, limit):
        path = self.seed_dir / filename
        return path.read_bytes() if path.exists() else None

    def add_history(self):
        archive.atomic_json(self.seed_dir / f'{self.second}.json', self.later_edition)
        archive.atomic_json(self.seed_dir / 'index.json', archive.make_index([self.first, self.second]))

    def test_initial_migration_verifies_each_seed(self):
        archive.restore(self.repository, self.fetch)
        seed_path = self.seed_dir / f'{self.first}.json'
        seed = json.loads(seed_path.read_bytes())
        seed['papers'][0]['title'] += ' changed'
        archive.atomic_json(seed_path, seed)
        with self.assertRaises(archive.RadarError):
            archive.restore(self.repository, self.fetch)

    def test_missing_bundle_cannot_erase_public_only_history(self):
        self.add_history()
        with self.assertRaises(archive.RadarError):
            archive.restore(self.repository, self.fetch)
        self.assertFalse((self.repository / f'{self.second}.json').exists())

    def test_corrupt_archive_or_conflicting_seed_is_rejected_before_write(self):
        self.add_history()
        archive.pack(self.seed_dir)
        path = self.repository / f'{self.first}.json'
        original = path.read_bytes()
        seed = json.loads(original)
        seed['papers'][0]['education_relevance'] = 'Conflicting interpretation'
        archive.atomic_json(path, seed)
        with self.assertRaises(archive.RadarError):
            archive.restore(self.repository, self.fetch)
        path.write_bytes(original)
        (self.seed_dir / archive.BUNDLE).write_bytes(b'bad')
        with self.assertRaises(archive.RadarError):
            archive.restore(self.repository, self.fetch)
        self.assertFalse((self.repository / f'{self.second}.json').exists())

    def test_round_trip_preserves_entire_public_history(self):
        self.add_history()
        archive.pack(self.seed_dir)
        archive.restore(self.repository, self.fetch)
        archive.pack(self.repository)
        self.assertEqual((self.repository / archive.BUNDLE).read_bytes(), (self.seed_dir / archive.BUNDLE).read_bytes())
        self.assertEqual(archive.read_local(self.repository), archive.read_local(self.seed_dir))

    def test_reviewed_translation_survives_restore_and_repack(self):
        self.add_history()
        seed = self.seed_dir / f'{self.first}.json'
        translated = json.loads(seed.read_bytes())
        previous = copy.deepcopy(translated)
        previous['papers'][0]['summary'][0] = 'Earlier editorial wording.'
        archive.atomic_json(seed, previous)
        archive.pack(self.seed_dir)
        with patch.object(archive, 'CHINESE_SEED_DIGEST', archive.edition_digest(previous)):
            archive.restore(self.repository, self.fetch)
            archive.pack(self.repository)
            editions = archive.read_local(self.repository)
            self.assertEqual(editions[self.first], translated)
            self.assertEqual(editions[self.second], self.later_edition)

            revised = copy.deepcopy(translated)
            revised['papers'][0]['title'] += ' changed'
            with self.assertRaises(archive.RadarError):
                archive.verify_overlap(self.first, previous, revised)
            with self.assertRaises(archive.RadarError):
                archive.verify_overlap(self.second, previous, translated)
            with self.assertRaises(archive.RadarError):
                archive.verify_overlap(self.first, translated, previous)

    def test_network_error_preserves_checkout(self):
        before = {p.name: p.read_bytes() for p in self.repository.iterdir()}
        def failure(filename, limit):
            raise ConnectionError('unavailable')
        with self.assertRaises(ConnectionError):
            archive.restore(self.repository, failure)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.repository.iterdir()})
