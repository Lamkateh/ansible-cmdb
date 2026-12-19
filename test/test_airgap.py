"""
Generated pages must work on machines without any network access.
"""
import os
import re
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser

TEST_DIR = os.path.dirname(os.path.realpath(__file__))
EXAMPLE_DIR = os.path.join(TEST_DIR, '..', 'example')

# Runs the CLI as if Ansible isn't installed
CLI_NO_ANSIBLE = (
    "import sys; sys.modules['ansible'] = None; "
    "from ansiblecmdb.cli import main; main()"
)


class ResourceParser(HTMLParser):
    """
    Collect the URLs of everything a browser loads when opening a page. Normal
    links (<a href>) are not included, since those aren't loaded.
    """
    def __init__(self, html):
        super().__init__()
        self.resources = []
        self.scripts = []
        self._tag = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self._tag = tag
        attrs = dict(attrs)
        for attr in ('src', 'srcset', 'data', 'poster'):
            if attrs.get(attr):
                self.resources.append(attrs[attr])
        if tag == 'link' and attrs.get('href'):
            self.resources.append(attrs['href'])
        self._css(attrs.get('style') or '')

    def handle_endtag(self, tag):
        self._tag = None

    def handle_data(self, data):
        if self._tag == 'style':
            self._css(data)
        elif self._tag == 'script':
            self.scripts.append(data)

    def _css(self, css):
        self.resources.extend(re.findall(r'url\(\s*["\']?([^"\')]+)', css))
        self.resources.extend(re.findall(r'@import\s+["\']([^"\']+)', css))


def run_cli(*args, cwd=None):
    return subprocess.run(
        [sys.executable, '-c', CLI_NO_ANSIBLE] + list(args),
        cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


class AirGapTestCase(unittest.TestCase):
    def generate(self, *args, cwd=None):
        result = run_cli('-q', '-i', os.path.join(EXAMPLE_DIR, 'hosts'), *args,
                         os.path.join(EXAMPLE_DIR, 'out'), cwd=cwd)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        return result.stdout.decode('utf-8')

    def testHtmlFancyIsSelfContained(self):
        """
        html_fancy embeds everything, whatever the value of local_js.
        """
        for params in ([], ['-p', 'local_js=0'], ['-p', 'local_js=1']):
            with self.subTest(params=params):
                page = ResourceParser(self.generate(*params))
                external = [r for r in page.resources if not r.startswith('data:')]
                self.assertEqual(external, [])
                self.assertTrue(any('jQuery v' in s for s in page.scripts))
                self.assertTrue(any('DataTables 2.' in s for s in page.scripts))
                # DataTables 1 names, which do nothing in DataTables 2
                self.assertNotRegex(page.scripts[-1], r'_filter\b|fnInitComplete|fnFilter|sType')

    def testHtmlFancySplitOnlyUsesOwnFiles(self):
        """
        html_fancy_split only loads files from within the cmdb/ dir.
        """
        with tempfile.TemporaryDirectory() as tmp_dir:
            self.generate('-t', 'html_fancy_split', cwd=tmp_dir)
            cmdb_dir = os.path.join(tmp_dir, 'cmdb')
            pages = [f for f in os.listdir(cmdb_dir) if f.endswith('.html')]
            self.assertGreater(len(pages), 1)
            for name in pages:
                with open(os.path.join(cmdb_dir, name), encoding='utf-8') as f:
                    page = ResourceParser(f.read())
                self.assertTrue([r for r in page.resources if r.endswith('.js')])
                for resource in page.resources:
                    if resource.startswith('data:'):
                        continue
                    self.assertRegex(resource, r'^static/')
                    self.assertTrue(os.path.isfile(os.path.join(cmdb_dir, resource)), resource)

    def testAnsibleApiWithoutAnsible(self):
        """
        Only --use-ansible-api needs Ansible, and says so if it's missing.
        """
        result = run_cli('--use-ansible-api', os.path.join(EXAMPLE_DIR, 'out'))
        self.assertEqual(result.returncode, 1)
        self.assertIn(b'requires Ansible', result.stderr)
        self.assertNotIn(b'Traceback', result.stderr)


if __name__ == '__main__':
    unittest.main()
