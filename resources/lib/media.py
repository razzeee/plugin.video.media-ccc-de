# coding: utf-8
from __future__ import print_function, division, absolute_import

import re
from urllib.parse import urlparse

from .recording import Recordings

ADDON_ART = 'icon.png'


def conference(data):
    if not data or not data.get('acronym') or not data.get('title'):
        raise ValueError('Conference has no identity')
    return {
        'acronym': data['acronym'],
        'slug': data.get('slug') or data['acronym'],
        'title': data['title'],
        'description': data.get('description') or '',
        'logo': data.get('logoUrl') or ADDON_ART,
        'last_release': data.get('eventLastReleasedAt'),
        'aspect_ratio': data.get('aspectRatio') or '16:9',
    }


def conferences(items):
    result = []
    for item in items or []:
        try:
            result.append(conference(item))
        except ValueError:
            continue
    return result


def clean_tags(tags, acronym=None):
    result = []
    acronym = (acronym or '').lower()
    room = re.compile(r'^(room|saal|stage|track|hall|b[üu]hne)[ -]?\w*$', re.I)
    for tag in tags or []:
        value = str(tag).strip()
        lower = value.lower()
        if not value or re.match(r'^\d{4}$', value) or value.isdigit():
            continue
        if lower == acronym or room.match(value):
            continue
        result.append(value)
    return result


def lecture(data, conference_fallback=None):
    if not data or not data.get('guid') or not data.get('title'):
        raise ValueError('Lecture has no identity')
    conf_data = data.get('conference') or conference_fallback or {}
    conf = {
        'acronym': conf_data.get('acronym') or '',
        'title': conf_data.get('title') or '',
        'logo': conf_data.get('logoUrl') or ADDON_ART,
    }
    images = data.get('images') or {}
    poster = images.get('posterUrl') or images.get('thumbUrl') or conf['logo']
    thumb = images.get('thumbUrl') or images.get('posterUrl') or conf['logo']
    return {
        'guid': data['guid'],
        'title': data['title'],
        'subtitle': data.get('subtitle') or '',
        'description': data.get('description') or '',
        'persons': data.get('persons') or [],
        'conference': conf,
        'language': data.get('originalLanguage'),
        'date': data.get('date'),
        'release_date': data.get('releaseDate'),
        'duration': data.get('duration') or 0,
        'view_count': data.get('viewCount'),
        'tags': clean_tags(data.get('tags'), conf['acronym']),
        'doi_url': data.get('doiUrl'),
        'source_url': data.get('link') or data.get('url'),
        'art': {'poster': poster, 'thumb': thumb, 'landscape': thumb,
                'icon': thumb},
    }


def rest_lecture(data):
    conference_data = {
        'title': data.get('conference_title') or '',
    }
    converted = {
        'guid': data.get('guid'),
        'title': data.get('title'),
        'subtitle': data.get('subtitle'),
        'description': data.get('description'),
        'persons': data.get('persons'),
        'conference': conference_data,
        'originalLanguage': data.get('original_language'),
        'date': data.get('date'),
        'releaseDate': data.get('release_date'),
        'duration': data.get('duration') or data.get('length'),
        'viewCount': data.get('view_count'),
        'tags': data.get('tags'),
        'link': data.get('link'),
        'url': data.get('frontend_link'),
        'images': {
            'posterUrl': data.get('poster_url'),
            'thumbUrl': data.get('thumb_url'),
        },
    }
    return lecture(converted)


def lectures(items, normalizer=lecture, conference_fallback=None):
    result = []
    for item in items or []:
        try:
            if normalizer is lecture:
                result.append(normalizer(item, conference_fallback))
            else:
                result.append(normalizer(item))
        except ValueError:
            continue
    return result


def resource(data):
    if not data or not _valid_url(data.get('url')):
        raise ValueError('Resource has no valid URL')
    return {
        'mime_type': data.get('mimeType') or 'video/mp4',
        'high_quality': data.get('highQuality'),
        'recording_url': data['url'],
        'length': data.get('duration') or 0,
        'size': data.get('size') or 0,
        'language': data.get('language'),
        'width': data.get('width') or 0,
        'height': data.get('height') or 0,
        'folder': data.get('filename') or '',
    }


def recordings(lecture_data):
    resources = []
    for item in (lecture_data.get('videos') or []):
        try:
            resources.append(resource(item))
        except ValueError:
            continue
    preferred = lecture_data.get('videoPreferred')
    try:
        preferred = resource(preferred) if preferred else None
    except ValueError:
        preferred = None
    return Recordings({'recordings': resources}, preferred=preferred)


def _valid_url(url):
    parsed = urlparse(url or '')
    return parsed.scheme in ('http', 'https') and bool(parsed.netloc)
