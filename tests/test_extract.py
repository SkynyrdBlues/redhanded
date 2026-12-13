import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prototype.images import extract, initial_state, share_url, validate_url

ID = '0123456789abcdef01234567'
URL = 'https://www.xiaohongshu.com/explore/' + ID


class ParserTests(unittest.TestCase):
    def page(self, images):
        note = {'noteId': ID, 'imageList': images}
        state = {'note': {'noteDetailMap': {ID: {'note': note}}}}
        return '<script>window.__INITIAL_STATE__=' + json.dumps(state) + ';</script>'

    def test_mobile_note(self):
        image = {'url': '//ci.xiaohongshu.com/a', 'width': 640, 'height': 480}
        note = {'noteId': ID, 'imageList': [image]}
        state = {'noteData': {'data': {'noteData': note}}}
        html = '<script>window.__INITIAL_STATE__=' + json.dumps(state) + '</script>'
        url = 'https://www.xiaohongshu.com/discovery/item/' + ID
        self.assertEqual(extract(html, url), [{
            'index': 1, 'width': 640, 'height': 480,
            'published_urls': ['https://ci.xiaohongshu.com/a'],
        }])
        with self.assertRaises(ValueError):
            extract(html, url.replace(ID, 'f' * 24))

    def test_preserves_order_and_duplicates(self):
        urls = ['https://sns-img-bd.xhscdn.com/' + key for key in 'bab']
        result = extract(self.page([{'urlDefault': u} for u in urls]), URL)
        self.assertEqual([i['published_urls'][0] for i in result], urls)
        self.assertEqual([i['index'] for i in result], [1, 2, 3])

    def test_undefined_outside_strings_only(self):
        state = initial_state('<script>window.__INITIAL_STATE__={"x":undefined,"title":"undefined } ;","escaped":"a\\\"b"};alert(1)</script>')
        self.assertIsNone(state['x'])
        self.assertEqual(state['title'], 'undefined } ;')
        self.assertEqual(state['escaped'], 'a"b')

    def test_rejects_empty_security_state(self):
        with self.assertRaises(ValueError):
            extract('<script>window.__INITIAL_STATE__={"global":{}}</script>', URL)

    def test_rejects_other_note(self):
        with self.assertRaises(ValueError):
            extract(self.page([{'urlDefault': 'https://ci.xiaohongshu.com/a'}]), URL.replace(ID, 'f' * 24))

    def test_missing_image_fails_instead_of_skipping(self):
        with self.assertRaises(ValueError):
            extract(self.page([{'url': 'https://ci.xiaohongshu.com/a'}, {}]), URL)

    def test_query_preserved(self):
        url = URL + '?xsec_token=a%3D&xsec_source=pc_share'
        self.assertEqual(share_url('分享 ' + url + ' 查看'), url)

    def test_host_boundary(self):
        for url in ['https://www.xiaohongshu.com.evil.test/a', 'https://evil.test/a', 'file:///tmp/a', 'https://user@www.xiaohongshu.com/a']:
            with self.assertRaises(ValueError):
                validate_url(url)
        with self.assertRaises(ValueError):
            validate_url('https://xhscdn.com.evil.test/a', True)

    def test_no_state(self):
        with self.assertRaises(ValueError):
            initial_state('<html>Login</html>')

    def test_info_list_and_https(self):
        result = extract(self.page([{'infoList': [{'url': 'http://ci.xiaohongshu.com/a'}]}]), URL)
        self.assertEqual(result[0]['published_urls'], ['https://ci.xiaohongshu.com/a'])


if __name__ == '__main__':
    unittest.main()
