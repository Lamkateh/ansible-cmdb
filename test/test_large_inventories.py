"""
The compact, lazy and compress options of html_fancy make the page smaller and
faster to open. They must show the same thing as the default output, and must
leave the default output alone.
"""
import base64
import doctest
import gzip
import os
import re
import subprocess
import sys
import unittest

import ansiblecmdb.util
from ansiblecmdb.facts import is_pseudo_mount

EXAMPLE_DIR = os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', 'example')
LAZY_RE = re.compile(
    r'<div class="collapsable lazy ([a-z]+)" style="min-height: 1px">'
    r'<script type="text/x-cmdb-details" data-compressed="([01])">(.*?)</script></div>',
    re.S)


def render(params=None, hash_seed='0'):
    cmd = [sys.executable, '-m', 'ansiblecmdb.cli', '-q', '-i', os.path.join(EXAMPLE_DIR, 'hosts')]
    if params:
        cmd += ['-p', params]
    cmd.append(os.path.join(EXAMPLE_DIR, 'out'))
    env = dict(os.environ, PYTHONHASHSEED=hash_seed)
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, check=True)
    return result.stdout.decode('utf-8')


def decode(payload, compressed):
    if compressed == '1':
        return gzip.decompress(base64.b64decode(payload)).decode('utf-8')
    return payload.replace('<\\', '<')


def unlazy(html):
    """
    Put the stored host details back in the page, like the browser does.
    """
    return LAZY_RE.sub(
        lambda m: '<div class="collapsable {}">{}</div>'.format(m.group(1), decode(m.group(3), m.group(2))),
        html)


def without_timestamp(html):
    return re.sub(r'Generated on <span class="detail">[^<]*<', '<', html)


def visible(html):
    """
    Remove what differs between the options without changing what is shown:
    the timestamp, the Javascript and whitespace.
    """
    html = without_timestamp(html)
    html = re.sub(r'<script>\s*\$\(document\).*?</script>', '', html, flags=re.S)
    html = re.sub(r'\s+', ' ', html)
    return re.sub(r' ?(<[^>]*>) ?', r'\1', html)


class LargeInventoryTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.default = render()

    def testDocs(self):
        failed, tested = doctest.testmod(ansiblecmdb.util)
        self.assertEqual(failed, 0)

    def testDefaultUnchanged(self):
        self.assertNotIn('x-cmdb-details', self.default)
        self.assertNotIn('cmdbDecode', self.default)
        self.assertEqual(without_timestamp(render('compact=0,lazy=0,compress=0')),
                         without_timestamp(self.default))

    def testHostLinks(self):
        # Must come after the overview is set up, since that scrolls the page
        for params in (None, 'lazy=1', 'summary=1'):
            html = render(params)
            self.assertLess(html.index("$('#host_overview_tbl').DataTable("),
                            html.index('cmdbOpenHost(location.hash)'))
            # Only pages that render hosts later have to keep them in place
            self.assertEqual('lazyTarget' in html, params == 'lazy=1')
        for params in ('host_details=0', 'host_details=0,summary=1'):
            self.assertNotIn('cmdbOpenHost(location.hash)', render(params))

    def testStableOrder(self):
        """The same input always gives the same page, with the hosts sorted."""
        self.assertEqual(without_timestamp(render(hash_seed='1')), without_timestamp(self.default))
        names = re.findall(r'<h3 [^>]*data-host-name="([^"]*)"', self.default)
        self.assertGreater(len(names), 10)
        self.assertEqual(names, sorted(names))

    def testCompact(self):
        compact = render('compact=1')
        self.assertLess(len(compact), len(self.default) * 0.8)
        self.assertEqual(visible(compact), visible(self.default))

    def testLazy(self):
        for params, compressed in (('lazy=1', '0'), ('compress=1', '1'), ('lazy=1,compress=1', '1')):
            with self.subTest(params=params):
                html = render(params)
                details = LAZY_RE.findall(html)
                self.assertEqual(len(details), self.default.count('<h3 class="toggle-collapse'))
                for _, flag, payload in details:
                    self.assertEqual(flag, compressed)
                    # Nothing in the stored text can end or change the <script>
                    self.assertNotRegex(payload, r'(?i)</script|<!--')
                self.assertIn('cmdbDecode', html)
                self.assertEqual(visible(unlazy(html)), visible(self.default))

    def testCompressIsSmaller(self):
        self.assertLess(len(render('compress=1')), len(render('compact=1')) * 0.8)

    def testSkipPseudoMounts(self):
        def mounts(html):
            """Return the mounts in the overview, and the rest of the page"""
            overview, details = html.split('<div id="hosts">')
            return re.findall(r'</span> (/\S*) <span class="usage_detail">', overview), details

        before, details_before = mounts(self.default)
        after, details_after = mounts(render('skip_pseudo_mounts=1'))
        self.assertIn('/var/xen/xc-install', before)
        self.assertNotIn('/var/xen/xc-install', after)
        self.assertEqual(before.count('/'), after.count('/'))
        self.assertIn('/boot', after)
        self.assertEqual(without_timestamp(details_after), without_timestamp(details_before))

    def testPseudoMount(self):
        for mount, expected in (
                ({'mount': '/snap/core/1', 'fstype': 'squashfs'}, True),
                ({'mount': '/', 'fstype': 'overlay'}, False),
                ({'mount': '/srv', 'fstype': 'ext4'}, False),
                ({'mount': '/srv', 'fstype': ['tmpfs']}, False),
                ({'mount': '/srv'}, False)):
            with self.subTest(mount=mount):
                self.assertEqual(is_pseudo_mount(mount), expected)


if __name__ == '__main__':
    unittest.main()
