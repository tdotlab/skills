"""Tests for sync.py, run against small throwaway git repos."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import sync

GIT = ['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com', '-c', 'commit.gpgsign=false']


def skill(name, description='Use when testing.', body='# Hi\n'):
    return f'---\nname: {name}\ndescription: {description}\n---\n\n{body}'


class SyncTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.base, sync.BASE = sync.BASE, self.tmp.as_uri() + '/'
        self.addCleanup(lambda: setattr(sync, 'BASE', self.base))
        self.root = self.tmp / 'mirror'
        (self.root / 'sync').mkdir(parents=True)
        self.sources(alpha='me/alpha')
        self.commit('me/alpha', {'LICENSE': 'MIT', 'skills/one/SKILL.md': skill('one'),
                                 'skills/one/references/more.md': 'more'})

    def sources(self, **repos):
        data = {t: {'repo': r, 'take': ['skills'], 'needs': t} for t, r in repos.items()}
        (self.root / 'sync/sources.json').write_text(json.dumps(data), encoding='utf-8')

    def commit(self, repo, files):
        """Write files (None deletes) and commit."""
        path = self.tmp / repo
        if not path.exists():
            path.mkdir(parents=True)
            subprocess.run(['git', 'init', '-q', str(path)], check=True)
        for name, text in files.items():
            f = path / name
            if text is None:
                f.unlink()
            else:
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(text, encoding='utf-8')
        subprocess.run(GIT + ['add', '-A'], cwd=path, check=True)
        subprocess.run(GIT + ['commit', '-qm', 'x'], cwd=path, check=True)

    def run_sync(self, **kw):
        return sync.sync(self.root, **kw)

    def text(self, path):
        return (self.root / 'tools' / path).read_text(encoding='utf-8')

    def test_first_copy_then_nothing_to_do(self):
        changes, problems = self.run_sync()
        self.assertEqual([c[2:] for c in changes], [('one', 'added')])
        self.assertEqual(problems, [])
        copy = self.text('alpha/one/SKILL.md')
        self.assertTrue(copy.startswith('---\nname: one\n'))
        self.assertIn('https://github.com/me/alpha/tree/HEAD/skills/one', copy)
        self.assertEqual(self.text('alpha/one/references/more.md'), 'more')
        self.assertEqual(self.text('alpha/one/LICENSE'), 'MIT')
        self.assertIn('| one |', self.text('README.md'))
        self.assertEqual(self.run_sync(), ([], []))

    def test_edits_at_the_source_arrive_and_edits_to_the_copy_are_undone(self):
        self.run_sync()
        self.commit('me/alpha', {'skills/one/SKILL.md': skill('one', body='# New\n'),
                                 'skills/one/references/more.md': None, 'skills/two/SKILL.md': skill('two')})
        changes, problems = self.run_sync()
        self.assertEqual([c[2:] for c in changes], [('one', 'updated'), ('two', 'added')])
        self.assertEqual(problems, [])
        self.assertIn('# New', self.text('alpha/one/SKILL.md'))
        self.assertFalse((self.root / 'tools/alpha/one/references').exists())
        (self.root / 'tools/alpha/one/SKILL.md').write_text('mine', encoding='utf-8')
        self.assertEqual(self.run_sync()[0][0][2:], ('one', 'updated'))

    def test_a_deleted_skill_is_reported_and_its_copy_kept(self):
        self.commit('me/alpha', {'skills/two/SKILL.md': skill('two')})
        self.run_sync()
        self.commit('me/alpha', {'skills/two/SKILL.md': None})
        changes, problems = self.run_sync()
        self.assertEqual(changes, [])
        self.assertIn('two is gone', problems[0][1])
        self.assertTrue((self.root / 'tools/alpha/two/SKILL.md').exists())

    def test_a_moved_folder_is_reported_and_copies_kept(self):
        self.run_sync()
        self.commit('me/alpha', {'skills/one/SKILL.md': None, 'elsewhere/one/SKILL.md': skill('one')})
        _, problems = self.run_sync()
        self.assertIn('no skills in skills/', problems[0][1])
        self.assertTrue((self.root / 'tools/alpha/one/SKILL.md').exists())

    def test_one_missing_repo_does_not_stop_the_others(self):
        self.sources(gone='me/nowhere', alpha='me/alpha')
        changes, problems = self.run_sync()
        self.assertEqual([c[2] for c in changes], ['one'])
        self.assertEqual([p[0] for p in problems], ['gone'])

    def test_clashing_names_are_refused(self):
        self.run_sync()
        self.commit('me/beta', {'LICENSE': 'MIT', 'skills/one/SKILL.md': skill('one', 'Other.')})
        self.commit('me/alpha', {'skills/mine/SKILL.md': skill('mine')})
        (self.root / 'skills/mine').mkdir(parents=True)
        (self.root / 'skills/mine/SKILL.md').write_text(skill('mine'), encoding='utf-8')
        self.sources(beta='me/beta', alpha='me/alpha')
        changes, problems = self.run_sync()
        self.assertEqual(changes, [])
        self.assertEqual(sorted(p[0] for p in problems), ['alpha', 'beta'])
        self.assertFalse((self.root / 'tools/beta').exists())
        self.assertFalse((self.root / 'tools/alpha/mine').exists())

    def test_no_license_means_no_copy(self):
        self.commit('me/beta', {'skills/b/SKILL.md': skill('b')})
        self.sources(beta='me/beta')
        changes, problems = self.run_sync()
        self.assertEqual(changes, [])
        self.assertIn('no license', problems[0][1])

    def test_a_colon_that_breaks_the_header_is_quoted(self):
        self.commit('me/alpha', {'skills/one/SKILL.md': skill('one', 'Fallout: New "Vegas" mods.')})
        self.run_sync()
        self.assertIn('description: "Fallout: New \\"Vegas\\" mods."\n', self.text('alpha/one/SKILL.md'))

    def test_a_bad_skill_is_skipped_and_the_good_one_copied(self):
        self.commit('me/alpha', {'skills/bad/SKILL.md': '# no header\n', 'skills/up/SKILL.md': skill('../up')})
        changes, problems = self.run_sync()
        self.assertEqual([c[2] for c in changes], ['one'])
        self.assertEqual(len(problems), 2)
        self.assertEqual(sorted(p.name for p in (self.root / 'tools/alpha').iterdir()), ['one'])

    @unittest.skipIf(os.name == 'nt', 'links need extra rights on Windows')
    def test_links_are_refused(self):
        (self.tmp / 'me/alpha/skills/one/passwd').symlink_to('/etc/passwd')
        self.commit('me/alpha', {})
        changes, problems = self.run_sync()
        self.assertEqual(changes, [])
        self.assertIn('link', problems[0][1])

    def test_check_changes_nothing(self):
        changes, _ = self.run_sync(check=True)
        self.assertEqual(len(changes), 1)
        self.assertFalse((self.root / 'tools').exists())

    def test_a_tool_taken_off_the_list_is_reported(self):
        self.run_sync()
        self.sources()
        self.assertIn('not in sync/sources.json', self.run_sync()[1][0][1])


if __name__ == '__main__':
    unittest.main()
