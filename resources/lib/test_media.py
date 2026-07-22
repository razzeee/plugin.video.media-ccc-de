# coding: utf-8
from __future__ import print_function, division, absolute_import

import pytest

from . import media


def sample_lecture(**changes):
    data = {
        'guid': 'guid-1',
        'title': 'A Talk',
        'subtitle': 'Details',
        'description': 'Plot',
        'persons': ['Ada', 'Grace'],
        'originalLanguage': 'eng',
        'date': '2025-01-02T12:00:00Z',
        'releaseDate': '2025-01-03',
        'duration': 1234,
        'viewCount': 42,
        'tags': ['2025', '1234', '38c3', 'Saal 1', 'Security'],
        'doiUrl': 'https://doi.org/example',
        'url': 'https://media.ccc.de/v/talk',
        'images': {'posterUrl': 'https://img/poster.jpg',
                   'thumbUrl': 'https://img/thumb.jpg'},
        'conference': {'acronym': '38c3', 'title': '38C3',
                       'logoUrl': 'https://img/logo.svg'},
    }
    data.update(changes)
    return data


def test_conference_normalization():
    result = media.conference({'acronym': '38c3', 'title': '38C3',
                               'slug': 'congress/2025/38c3'})
    assert result['logo'] == media.ADDON_ART
    assert result['description'] == ''


def test_partial_conference_listing_skips_invalid_items():
    result = media.conferences([
        {'title': 'No acronym'},
        {'acronym': '38c3', 'title': '38C3'},
    ])
    assert [item['acronym'] for item in result] == ['38c3']


def test_lecture_metadata_and_artwork():
    result = media.lecture(sample_lecture())
    assert result['art']['poster'] == 'https://img/poster.jpg'
    assert result['art']['thumb'] == 'https://img/thumb.jpg'
    assert result['persons'] == ['Ada', 'Grace']
    assert result['conference']['title'] == '38C3'
    assert result['tags'] == ['Security']


@pytest.mark.parametrize('images,expected_poster,expected_thumb', [
    ({'thumbUrl': 'https://img/thumb.jpg'},
     'https://img/thumb.jpg', 'https://img/thumb.jpg'),
    ({}, 'https://img/logo.svg', 'https://img/logo.svg'),
])
def test_artwork_fallback(images, expected_poster, expected_thumb):
    result = media.lecture(sample_lecture(images=images))
    assert result['art']['poster'] == expected_poster
    assert result['art']['thumb'] == expected_thumb


def test_optional_lecture_metadata_can_be_absent():
    result = media.lecture({'guid': 'one', 'title': 'Minimal'})
    assert result['description'] == ''
    assert result['duration'] == 0
    assert result['art']['thumb'] == media.ADDON_ART


def test_invalid_identity_is_rejected():
    with pytest.raises(ValueError):
        media.lecture({'title': 'No guid'})


def test_partial_listing_skips_invalid_lectures():
    result = media.lectures([
        {'title': 'No guid'},
        {'guid': 'one', 'title': 'Valid'},
    ])
    assert [item['guid'] for item in result] == ['one']


def test_graphql_resources_use_preferences_and_server_fallback():
    hd_webm = {'url': 'https://cdn/hd.webm', 'mimeType': 'video/webm',
               'highQuality': True, 'language': 'eng'}
    sd_mp4 = {'url': 'https://cdn/sd.mp4', 'mimeType': 'video/mp4',
              'highQuality': False, 'language': 'eng'}
    preferred = {'url': 'https://cdn/preferred.mp4', 'mimeType': 'video/mp4',
                 'highQuality': True, 'language': 'eng'}
    recordings = media.recordings({'videos': [hd_webm, sd_mp4],
                                   'videoPreferred': preferred})

    assert recordings.preferred_recording('sd', 'mp4').url.endswith('sd.mp4')
    assert recordings.preferred_recording('hd', 'mp4').url.endswith(
        'preferred.mp4')


def test_malformed_resource_urls_are_skipped():
    recordings = media.recordings({
        'videos': [{'url': 'not-a-url', 'mimeType': 'video/mp4'}]})
    assert recordings.recordings == []
