# coding: utf-8
from __future__ import print_function, division, absolute_import

import pytest
import requests

from . import graphql
from .graphql import TIMEOUT
from .http import FetchError


class Response(object):
    def __init__(self, body=None, error=None):
        self.body = body
        self.error = error

    def raise_for_status(self):
        if self.error:
            raise self.error

    def json(self):
        if isinstance(self.body, Exception):
            raise self.body
        return self.body


def test_request_payload_and_success(monkeypatch):
    sent = {}

    def post(url, **kwargs):
        sent.update({'url': url}, **kwargs)
        return Response({'data': {'lectures': [{'guid': 'one'}]}})

    monkeypatch.setattr(graphql.requests, 'post', post)
    result = graphql.request(
        'query Talks($first: Int!) { lectures(first: $first) { guid } }',
        {'first': 1}, 'lectures')

    assert result == {'lectures': [{'guid': 'one'}]}
    assert sent['url'] == graphql.GRAPHQL_URL
    assert sent['timeout'] == TIMEOUT
    assert sent['json']['operationName'] == 'Talks'
    assert sent['json']['variables'] == {'first': 1}


@pytest.mark.parametrize('response', [
    Response(error=requests.RequestException('offline')),
    Response(ValueError('bad json')),
    Response([]),
    Response({'errors': [{'message': 'bad query'}], 'data': {'lectures': []}}),
    Response({'data': {}}),
    Response({'data': {'lectures': None}}),
])
def test_request_rejects_failures(monkeypatch, response):
    monkeypatch.setattr(graphql.requests, 'post',
                        lambda *args, **kwargs: response)
    with pytest.raises(FetchError):
        graphql.request('query Talks { lectures { guid } }', {}, 'lectures')


def test_operations_send_expected_variables(monkeypatch):
    calls = []

    def fake_request(query, variables, root):
        calls.append((query, variables, root))
        return {root: []}

    monkeypatch.setattr(graphql, 'request', fake_request)
    graphql.popular(50, 100)
    graphql.search('privacy', 3)

    assert calls[0][1:] == ({'first': 50, 'offset': 100}, 'lectures')
    assert 'viewCount_DESC' in calls[0][0]
    assert calls[1][1:] == ({'query': 'privacy', 'page': 3},
                            'lectureSearch')


def test_playback_query_only_requests_selection_fields():
    assert 'videos {' in graphql.PLAYBACK_QUERY
    assert 'videoPreferred {' in graphql.PLAYBACK_QUERY
    assert 'slides {' not in graphql.PLAYBACK_QUERY
    assert 'subtitles {' not in graphql.PLAYBACK_QUERY
    assert 'audios {' not in graphql.PLAYBACK_QUERY
    assert ' height ' not in graphql.PLAYBACK_QUERY
    assert ' duration ' not in graphql.PLAYBACK_QUERY
