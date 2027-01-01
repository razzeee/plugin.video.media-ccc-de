# coding: utf-8
import json

import pytest
import requests

from . import http

pytest_plugins = ['resources.lib.test_programme']


@pytest.fixture
def guide(scheduled):
    scheduled.events[:] = [dict(title='Recording', guid='abc', date=None,
                                 url=http.BASE_URL + 'events/0',
                                 thumb_url='art.jpg', persons=['Ada'])]
    scheduled.responses[http.BASE_URL + 'events/0'] = dict(recordings=[
        dict(recording_url='talk.webm', mime_type='video/webm')])
    scheduled.sessions = [dict(title='Session', guid='abc',
                                date='2026-02-02T00:15:00+02:00',
                                duration='01:15')]
    day = dict(date='2026-02-01', rooms={'Hall': scheduled.sessions})
    scheduled.document = dict(schedule=dict(conference=dict(days=[day])))
    return scheduled


@pytest.mark.parametrize('acronym,year', [('39c3', '2025'), ('40c3', '2026')])
def test_discover_congress_schedule_on_open(guide, acronym, year):
    data = guide.responses[http.BASE_URL + 'conferences/demo']
    data.update(acronym=acronym, slug='congress/' + year, schedule_url='',
                link=f'https://events.ccc.de/congress/{year}/')
    guide.schedule_url = (
        f'https://api.events.ccc.de/congress/{year}/schedule.json')
    day = guide.document['schedule']['conference']['days'][0]
    day['date'] = year + '-12-27'
    guide.sessions[0]['date'] = year + '-12-27T11:00:00+01:00'
    guide.sessions.append(dict(title='Discussion', start='12:30'))
    guide.browse()
    assert 'Programme' in guide.directory
    assert not guide.requests
    guide.open()
    assert len(guide.requests) == 1
    recording, discussion = guide.talks.items
    assert recording.label == '11:00  Recording'
    assert 'No recording' in discussion.label
    guide.press('ok')
    assert guide.resolved == ['talk.webm']


def test_congress_timeout_keeps_timed_recording(guide):
    data = guide.responses[http.BASE_URL + 'conferences/demo']
    del data['schedule_url']
    data.update(acronym='39c3', slug='congress/2025')
    guide.schedule_url = (
        'https://api.events.ccc.de/congress/2025/schedule.json')
    guide.document = requests.Timeout()
    guide.events[0]['date'] = '2025-12-27T11:00:00+01:00'
    guide.browse()
    guide.open()
    assert len(guide.requests) == 1
    assert guide.talks.items[0].label == '11:00  Recording'


@pytest.mark.parametrize('metadata', [
    dict(acronym='camp', slug='camp/2026'),
    dict(acronym='camp', slug='congress/2026'),
    dict(acronym='40c3-meta', slug='congress/2026-meta'),
    dict(acronym='40c3', slug='congress'),
    dict(acronym='40c3', slug='congress/2026',
         webgen_location='congress/2025'),
    dict(acronym='40c3', slug='congress/2026',
         link='https://events.ccc.de/congress/2025/'),
])
def test_skip_unrelated_or_ambiguous_editions(guide, metadata):
    data = guide.responses[http.BASE_URL + 'conferences/demo']
    data.update(metadata, schedule_url=None)
    guide.browse()
    assert 'Programme' not in guide.directory
    guide.events[0]['date'] = '2026-12-27T11:00:00+01:00'
    guide.browse()
    guide.open()
    assert guide.talks.items[0].label == '11:00  Recording'
    assert not guide.requests


def test_open_schedule_and_play_undated_recording(guide):
    data = guide.responses[http.BASE_URL + 'conferences/demo']
    data.update(acronym='40c3', slug='congress/2026')
    guide.browse()
    assert not guide.requests
    guide.open()
    assert 0 < guide.requests[0] <= 10
    assert guide.day == '2026-02-01'
    talk, = guide.talks.items
    assert talk.label == '00:15  Recording'
    assert talk.properties['speakers'] == 'Ada'
    assert talk.properties['thumb'] == 'art.jpg'
    guide.press('ok')
    assert guide.resolved == ['talk.webm']


def test_clock_times_follow_the_organisers_day(guide):
    day = guide.document['schedule']['conference']['days'][0]
    day['start'] = '2026-02-01T09:00:00+02:00'
    guide.sessions[:] = [
        dict(title='Late', start='00:15', duration='00:30:00'),
        dict(title='Evening', start='23:30'),
    ]
    guide.document = b'\xef\xbb\xbf\n' + json.dumps(guide.document).encode()
    guide.browse()
    guide.open()
    evening, late = guide.talks.items
    assert evening.label.startswith('23:30  Evening')
    assert late.label.startswith('00:15  Late')
    assert late.properties['description'] == 'Hall, 30 min'


@pytest.mark.parametrize('next_start', [None, '2026-02-02T04:00:00+02:00'])
def test_overnight_recordings_without_day_end(guide, next_start):
    days = guide.document['schedule']['conference']['days']
    days[0]['start'] = '2026-02-01T06:00:00+02:00'
    if next_start:
        days.append(dict(date='2026-02-02', start=next_start))
    guide.events[0].update(guid='other', date='2026-02-02T00:15:00+02:00')
    guide.events.append(dict(title='Tomorrow', url=http.BASE_URL + 'events/1',
                             date=next_start or '2026-02-02T06:00:00+02:00'))
    guide.browse()
    guide.open()
    assert [item.label for item in guide.talks.items] == [
        '00:15  Session  No recording', '00:15  Recording']
    guide.press('page down')
    assert guide.day == '2026-02-02'
    assert guide.talks.items[0].properties['title'] == 'Tomorrow'


def test_overnight_recordings_follow_the_published_day(guide):
    day = guide.document['schedule']['conference']['days'][0]
    day.update(day_start='2026-02-01T06:00:00+02:00',
               day_end='2026-02-02T06:00:00+02:00')
    guide.sessions.append(dict(title='Evening', start='23:30'))
    guide.sessions.append(dict(title='Late', start='00:45'))
    guide.events[0]['date'] = '2026-02-02T00:15:00+02:00'
    guide.events.extend([
        dict(title='Extra', date='2026-02-01T22:30:00Z',
             url=http.BASE_URL + 'events/1'),
        dict(title='Tomorrow', date='2026-02-02T06:00:00+02:00',
             url=http.BASE_URL + 'events/2')])
    guide.browse()
    guide.open()
    assert [item.label for item in guide.talks.items] == [
        '23:30  Evening  No recording', '00:15  Recording', '00:30  Extra',
        '00:45  Late  No recording']
    guide.press('right')
    guide.press('down')
    assert guide.talks.items[guide.talks.position].label == '00:30  Extra'
    guide.press('page down')
    assert guide.talks.visible
    assert [item.label for item in guide.talks.items] == ['06:00  Tomorrow']


def test_utc_session_uses_the_conference_day_offset(guide):
    day = guide.document['schedule']['conference']['days'][0]
    day['day_start'] = '2026-02-01T06:00:00+02:00'
    guide.sessions[0]['date'] = '2026-02-01T22:15:00Z'
    guide.sessions.append(dict(title='Evening', start='23:30'))
    guide.browse()
    guide.open()
    assert [item.label for item in guide.talks.items] == [
        '23:30  Evening  No recording', '00:15  Recording']


def test_repeated_recording_in_a_partial_schedule_plays_once(guide):
    guide.events[0]['date'] = '2026-02-01T22:00:00+02:00'
    guide.events.append(guide.events[0].copy())
    guide.events.append(dict(title='Other', date='2026-02-01T23:15:00+02:00',
                             url=http.BASE_URL + 'events/1'))
    guide.browse()
    guide.open()
    assert [item.label for item in guide.talks.items] == [
        '23:15  Other', '00:15  Recording']
    guide.press('up')
    guide.press('ok')
    assert guide.resolved == ['talk.webm']


def test_one_recording_with_conflicting_codes_stays_unmatched(guide):
    guide.sessions[0]['code'] = 'A'
    guide.sessions.append(dict(title='Other', code='B', start='23:30'))
    guide.events[:] = [
        dict(title='Recording', url=http.BASE_URL + 'events/1',
             date='2026-02-01T22:00:00+02:00', link='/talk/' + code + '/')
        for code in 'AB']
    guide.browse()
    guide.open()
    assert [item.label for item in guide.talks.items] == [
        '22:00  Recording', '23:30  Other  No recording',
        '00:15  Session  No recording']


def test_same_title_does_not_replace_missing_recording(guide):
    guide.events[0].update(date='2026-02-01T22:00:00+02:00', guid='other')
    guide.sessions[0].update(title='Recording', language='de',
                             persons=[dict(public_name='Sam')],
                             abstract='A midnight session.')
    guide.browse()
    guide.open()
    recording, session = guide.talks.items
    assert recording.label == '22:00  Recording'
    assert 'No recording' in session.label
    assert session.properties['speakers'] == 'Sam'
    assert session.properties['language'] == 'de'
    guide.press('up')
    assert guide.talks.items[guide.talks.position] is session
    assert session.properties['status'] == 'No recording'
    guide.press('ok')
    assert not guide.resolved
    assert not guide.views
    message = guide.dialog.ok.call_args.args[1]
    assert 'Hall, 75 min' in session.properties['description']
    assert 'A midnight session.' in message


@pytest.mark.parametrize('identifier', [
    dict(code='AB1234'),
    dict(url='https://pretalx.example/demo/talk/AB1234/'),
])
def test_pretalx_code_with_different_guids(guide, identifier):
    guide.events[0]['link'] = 'https://example.org/demo/talk/AB1234/?lang=en'
    guide.sessions[0].update(identifier, guid='new')
    guide.browse()
    guide.open()
    guide.press('ok')
    assert guide.resolved == ['talk.webm']


@pytest.mark.parametrize('guids,codes', [
    (['abc', 'abc'], [None, None]),
    (['other', 'third'], ['A', 'A']),
    (['abc', 'other'], ['B', 'A']),
])
@pytest.mark.parametrize('duplicate', ['sessions', 'recordings'])
def test_ambiguous_and_conflicting_identifiers(guide, guids, codes, duplicate):
    guide.events[0]['link'] = 'https://example.org/demo/talk/A/'
    guide.sessions[0]['code'] = 'A'
    if duplicate == 'sessions':
        guide.sessions[:] = [dict(guide.sessions[0], guid=guid, code=code)
                             for guid, code in zip(guids, codes)]
    else:
        guide.events[:] = [
            dict(title='Talk', date=None, guid=guid,
                 url=http.BASE_URL + 'events/' + str(i),
                 link='https://example.org/demo/talk/' + code if code else '')
            for i, (guid, code) in enumerate(zip(guids, codes))]
    guide.browse()
    guide.open()
    assert all('No recording' in item.label for item in guide.talks.items)


@pytest.mark.parametrize('status,document', [
    (200, requests.Timeout()), (503, None), (200, b'{'),
    (200, ['unsupported']), (200, {'schedule': None}),
])
def test_schedule_failure_keeps_timed_recordings(guide, status, document):
    guide.status = status
    if document is not None:
        guide.document = document
    guide.events[0]['date'] = '2026-02-01T10:00:00Z'
    guide.browse()
    guide.open()
    talk, = guide.talks.items
    assert talk.label == '10:00  Recording'


def test_no_timed_entries(guide):
    guide.document = {}
    guide.browse()
    guide.open()
    guide.dialog.ok.assert_called_once()
    assert 'No scheduled sessions' in guide.dialog.ok.call_args.args[1]
    assert not guide.resolved


def test_incomplete_entries_do_not_hide_valid_sessions(guide):
    guide.document['schedule']['conference']['days'].insert(0, None)
    guide.sessions[:0] = [None, {}, dict(title='Invalid', guid='abc',
                                        date='invalid')]
    guide.sessions.append(dict(title='Evening', start='23:30', duration='?',
                               persons=[None, {}, dict(name='Pat')],
                               description={}, language=[]))
    guide.browse()
    guide.open()
    evening, recording = guide.talks.items
    assert evening.label.startswith('23:30  Evening')
    assert evening.properties['speakers'] == 'Pat'
    assert evening.properties['language'] == ''
    assert evening.properties['description'] == 'Hall'
    assert recording.label == '00:15  Recording'


def test_conflicting_session_codes(guide):
    guide.sessions[0].update(code='A', url='/talk/B/')
    guide.events[0]['link'] = '/talk/A/'
    guide.events.append(dict(title='Other', url=http.BASE_URL + 'events/1',
                             link='/talk/B/'))
    guide.browse()
    guide.open()
    assert guide.talks.items[0].label == '00:15  Session  No recording'
    guide.press('ok')
    assert not guide.resolved


def test_different_talk_codes_conflict_even_with_matching_guid(guide):
    guide.events[0]['link'] = 'https://example.org/demo/talk/AB1234/'
    guide.sessions[0]['code'] = 'CD5678'
    guide.browse()
    guide.open()
    assert 'No recording' in guide.talks.items[0].label


def test_oversized_schedule_uses_recording_time(guide):
    guide.document = json.dumps(guide.document).encode() + b' ' * (16 << 20)
    guide.events[0]['date'] = '2026-02-01T10:00:00Z'
    guide.browse()
    guide.open()
    talk, = guide.talks.items
    assert talk.label == '10:00  Recording'
