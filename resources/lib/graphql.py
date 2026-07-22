# coding: utf-8
from __future__ import print_function, division, absolute_import

import requests

from . import gui
from .http import FetchError

GRAPHQL_URL = 'https://media.ccc.de/graphql'
TIMEOUT = (5, 30)

CONFERENCE_FIELDS = '''
    acronym aspectRatio description eventLastReleasedAt logoUrl slug title
'''

LECTURE_FIELDS = '''
    guid title subtitle description persons originalLanguage date releaseDate
    duration viewCount tags doiUrl link url
    images { posterUrl thumbUrl }
    conference { acronym title logoUrl }
'''

CONFERENCES_QUERY = '''query Conferences($first: Int!, $offset: Int!) {
  conferences(first: $first, offset: $offset) { %s }
}''' % CONFERENCE_FIELDS

CONFERENCE_QUERY = '''query Conference($id: ID!, $first: Int!, $after: String) {
  conference(id: $id) {
    %s
    lectures(first: $first, after: $after) {
      nodes { %s }
      pageInfo { endCursor hasNextPage }
    }
  }
}''' % (CONFERENCE_FIELDS, LECTURE_FIELDS)

POPULAR_QUERY = '''query Popular($first: Int!, $offset: Int!) {
  lectures(first: $first, offset: $offset, orderBy: viewCount_DESC) { %s }
}''' % LECTURE_FIELDS

SEARCH_QUERY = '''query Search($query: String!, $page: Int!) {
  lectureSearch(query: $query, page: $page) { %s }
}''' % LECTURE_FIELDS

PLAYBACK_QUERY = '''query Playback($guid: ID!) {
  lecture(guid: $guid) {
    guid
    videos {
      filename highQuality language mimeType url
    }
    videoPreferred {
      filename highQuality language mimeType url
    }
  }
}'''


def request(query, variables, root):
    operation = query.lstrip().split(None, 2)[1].split('(')[0]
    payload = {'query': query, 'variables': variables,
               'operationName': operation}
    try:
        response = requests.post(GRAPHQL_URL, json=payload, timeout=TIMEOUT)
        response.raise_for_status()
        body = response.json()
    except (requests.RequestException, ValueError) as error:
        gui.err('Can\'t fetch GraphQL %s: %s' % (operation, error))
        raise FetchError(error)

    if not isinstance(body, dict):
        error = FetchError('Invalid GraphQL response')
        gui.err(str(error))
        raise error
    if body.get('errors'):
        error = FetchError(body['errors'])
        gui.err('GraphQL %s failed: %s' % (operation, body['errors']))
        raise error
    if (not isinstance(body.get('data'), dict) or
            body['data'].get(root) is None):
        error = FetchError('Missing GraphQL data for %s' % root)
        gui.err(str(error))
        raise error
    return body['data']


def conferences(first, offset):
    return request(CONFERENCES_QUERY, {'first': first, 'offset': offset},
                   'conferences')['conferences']


def conference_details(identifier, first, after=None):
    variables = {'id': identifier, 'first': first, 'after': after}
    return request(CONFERENCE_QUERY, variables, 'conference')['conference']


def popular(first, offset):
    return request(POPULAR_QUERY, {'first': first, 'offset': offset},
                   'lectures')['lectures']


def search(query, page):
    return request(SEARCH_QUERY, {'query': query, 'page': page},
                   'lectureSearch')['lectureSearch']


def playback(guid):
    return request(PLAYBACK_QUERY, {'guid': guid}, 'lecture')['lecture']
