# coding: utf-8
from __future__ import print_function, division, absolute_import

import requests

from . import gui
from .http import FetchError

GRAPHQL_URL = 'https://media.ccc.de/graphql'
TIMEOUT = (5, 30)

LECTURE_FIELDS = '''
    guid title subtitle description persons originalLanguage date releaseDate
    duration viewCount tags doiUrl link url
    images { posterUrl thumbUrl }
    conference { acronym title logoUrl }
'''

POPULAR_QUERY = '''query Popular($first: Int!, $offset: Int!) {
  lectures(first: $first, offset: $offset, orderBy: viewCount_DESC) { %s }
}''' % LECTURE_FIELDS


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


def popular(first, offset):
    return request(POPULAR_QUERY, {'first': first, 'offset': offset},
                   'lectures')['lectures']
