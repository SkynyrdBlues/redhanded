import argparse
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

PAGE_HOSTS = {'www.xiaohongshu.com', 'xiaohongshu.com', 'xhslink.com', 'xhslink.cn'}
TOKENS = re.compile(r'"(?:\\.|[^"\\])*"|\bundefined\b', re.S)


def validate_url(url, media=False):
    parts = urlsplit(url)
    host = parts.hostname or ''
    allowed = (host == 'ci.xiaohongshu.com' or host.endswith('.xhscdn.com')) if media else host in PAGE_HOSTS
    if (parts.scheme not in {'http', 'https'} or not allowed or parts.username
            or parts.password or parts.port not in (None, 80, 443)):
        raise ValueError('Unsupported URL')


def share_url(text):
    for match in re.finditer(r'https?://[^\s<>"\x27，。；！？【】]+', text):
        url = match.group().rstrip('),.;!')
        if urlsplit(url).hostname in PAGE_HOSTS:
            validate_url(url)
            return url
    raise ValueError('No Xiaohongshu URL found')


def initial_state(html):
    for script in re.findall(r'<script\b[^>]*>(.*?)</script\s*>', html, re.S | re.I):
        match = re.search(r'(?:window\.)?__INITIAL_STATE__\s*=\s*', script)
        if match:
            text = TOKENS.sub(lambda m: 'null' if m.group() == 'undefined' else m.group(), script[match.end():])
            state, _ = json.JSONDecoder().raw_decode(text.lstrip())
            if isinstance(state, dict):
                return state
    raise ValueError('No valid initial state found')


def images_from_state(state, note_id):
    entry = state.get('note', {}).get('noteDetailMap', {}).get(note_id, {})
    note = entry.get('note') or state.get('noteData', {}).get('data', {}).get('noteData')
    if not isinstance(note, dict) or note.get('noteId') != note_id:
        raise ValueError('Requested note is absent')
    if note.get('type') == 'video':
        raise ValueError('Expected a photo note')
    images = note.get('imageList')
    if not isinstance(images, list) or not images:
        raise ValueError('No images found')
    result = []
    for index, image in enumerate(images, 1):
        candidates = [image.get(key) for key in ('urlDefault', 'url', 'urlPre')]
        candidates.extend(info.get('url') for info in image.get('infoList', []) if isinstance(info, dict))
        urls = []
        for url in candidates:
            if not isinstance(url, str) or not url:
                continue
            if url.startswith('//'):
                url = 'https:' + url
            validate_url(url, media=True)
            if url.startswith('http:'):
                url = 'https:' + url[5:]
            if url not in urls:
                urls.append(url)
        if not urls:
            raise ValueError(f'Image {index} has no published URL')
        result.append({'index': index, 'width': image.get('width'),
                       'height': image.get('height'), 'published_urls': urls})
    return result


def extract(html, url):
    url = share_url(url)
    match = re.fullmatch(r'/(?:explore|discovery/item)/([0-9a-f]{24})/?', urlsplit(url).path)
    if not match:
        raise ValueError('Expected a full note URL')
    return images_from_state(initial_state(html), match[1])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('html', type=Path)
    parser.add_argument('url')
    args = parser.parse_args()
    try:
        images = extract(args.html.read_text(encoding='utf-8'), args.url)
    except (OSError, ValueError, TypeError, AttributeError) as error:
        parser.exit(1, f'{error}\n')
    print(json.dumps(images, ensure_ascii=False, indent=2))
