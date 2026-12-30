import base64
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import tempfile
import unittest


@unittest.skipUnless(shutil.which('cherri'), 'Requires Cherri')
class ShortcutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = Path(__file__).resolve().parents[1] / 'prototype/download.cherri'
        with tempfile.TemporaryDirectory() as folder:
            shutil.copy(source, folder)
            subprocess.run(['cherri', source.name, '--skip-sign'], cwd=folder, check=True)
            data = (Path(folder) / 'redhanded_unsigned.shortcut').read_bytes()
        actions = plistlib.loads(data)['WFWorkflowActions']
        params = [a.get('WFWorkflowActionParameters', {}) for a in actions]
        cls.actions = actions
        cls.named = {p['CustomOutputName']: p for p in params if 'CustomOutputName' in p}

    def test_animated_webp_flag(self):
        pattern = self.named['signature']['WFMatchTextPattern']
        header = b'RIFF\x20\0\0\0WEBPVP8X\x0a\0\0\0'
        for flag in range(64):
            encoded = base64.b64encode(header + bytes([flag]) + bytes(9)).decode()
            self.assertEqual(bool(re.match(pattern, encoded)), (flag & 3) == 2)

    def test_invalid_downloads(self):
        image = self.named['signature']['WFMatchTextPattern']
        video = self.named['mp4Header']['WFTextActionText']
        for data in (b'', b'<html>Access denied</html>', b'{"error":"unavailable"}',
                     b'GIF89a', bytes.fromhex('ffd8ff'), b'RIFF', b'gif89a' + bytes(32)):
            encoded = base64.b64encode(data).decode()
            self.assertNotRegex(encoded, image)
            self.assertNotRegex(encoded, video)

    def test_video_header(self):
        pattern = self.named['mp4Header']['WFTextActionText']
        for tag in (b'ftyp', b'mdat', b'html'):
            data = (24).to_bytes(4, 'big') + tag + b'isom' + bytes(12)
            encoded = base64.b64encode(data).decode()
            self.assertEqual(bool(re.match(pattern, encoded)), tag == b'ftyp')
            self.assertNotRegex(encoded[:16], pattern)

    def test_original_files_reach_save_actions(self):
        saved = []
        for action in self.actions:
            if action['WFWorkflowActionIdentifier'].endswith(('.savetocameraroll', '.documentpicker.save')):
                saved.append(action['WFWorkflowActionParameters']['WFInput']['Value']['OutputUUID'])
        expected = ['file', 'photo', 'motion', 'photo']
        self.assertEqual(saved, [self.named[name]['UUID'] for name in expected])

    def test_stream_urls(self):
        pattern = self.named['streamPattern']['WFTextActionText']
        url = 'mp4/hevc/https://sns-video-v4.xhscdn.com/stream/'
        self.assertRegex(url + 'video.mp4?key=abc', pattern)
        self.assertNotRegex(url + 'preview.mp4', pattern)
        self.assertNotRegex(url + 'video.jpg', pattern)
        self.assertNotRegex(url.replace('xhscdn.com', 'example.org') + 'video.mp4', pattern)
