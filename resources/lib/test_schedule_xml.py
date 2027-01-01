# coding: utf-8
import pytest
import requests

pytest_plugins = ['resources.lib.test_programme']


@pytest.fixture
def festival(scheduled):
    scheduled.document = b'''
        <schedule><day date="2026-02-01"><room name="Hall">
          <event guid="evening">
            <date>2026-02-01T22:30:00+02:00</date>
            <duration>01:15</duration><title>Evening</title>
          </event>
          <event guid="night">
            <date>2026-02-02T00:15:00+02:00</date>
            <title>Night</title><persons><person>Ada</person></persons>
            <description>Stargazing</description><language>en</language>
          </event>
        </room></day></schedule>'''

    return scheduled


def test_conflicting_session_codes(festival):
    festival.document = festival.document.replace(
        b'<duration>', b'<code>A</code><url>/talk/B/</url><duration>')
    for event, code in zip(festival.events, 'AB'):
        event['link'] = '/talk/' + code + '/'
    festival.browse()
    festival.open()
    assert [item.label for item in festival.talks.items] == [
        '10:00  Opening', '12:15  Lunch',
        '22:30  Evening  No recording', '00:15  Night  No recording']


def test_schedule_only(festival):
    festival.events.clear()
    festival.browse()
    assert festival.requests == []
    festival.open()
    timeout, = festival.requests
    assert 0 < timeout <= 10
    assert festival.day == '2026-02-01'
    evening, night = festival.talks.items
    assert evening.label == '22:30  Evening  No recording'
    assert night.label == '00:15  Night  No recording'
    assert night.properties['speakers'] == 'Ada'
    assert night.properties['language'] == 'en'
    festival.press('right')
    festival.press('ok')
    festival.dialog.ok.assert_called_once_with('Night', 'Stargazing')
    assert festival.resolved == festival.views == []


def test_overlapping_talks_stay_visible_after_scrolling_and_playback(festival):
    festival.events[:] = [dict(festival.events[0], guid='night')]
    festival.responses[festival.events[0]['url']] = dict(recordings=[
        dict(recording_url='night.webm', mime_type='video/webm')])
    rooms = b''.join(
        b'<room name="Hall %d"><event><start>23:45</start>'
        b'<duration>00:45</duration><title>Panel</title></event></room>' % i
        for i in range(8))
    festival.document = b'''
        <schedule><day date="2026-01-31"><room>
          <event><start>14:00</start><title>Welcome</title></event>
        </room></day>
        <day date="2026-02-01" start="2026-02-01T06:00:00+02:00">
        ''' + rooms + b'''
        <room name="Studio">
          <event><start>00:00</start><duration>00:30</duration>
            <title>First</title></event>
          <event guid="night"><start>00:00</start><duration>00:30</duration>
            <title>Second</title></event>
          <event><start>00:10</start><title>Flash</title></event>
        </room></day></schedule>'''
    festival.browse()
    festival.open()
    festival.press('page down')
    for _ in range(8):
        festival.press('down')

    def selected():
        return festival.talks.items[festival.talks.position].properties

    assert selected()['title'] == 'First'
    festival.press('right')
    festival.press('ok')
    assert festival.resolved == ['night.webm']
    festival.window.onInit()
    assert festival.day == '2026-02-01'
    assert selected()['title'] == 'Lunch'
    blocks = {b.label: b for b in festival.grid}
    assert blocks['First'].y < blocks['Lunch'].y
    assert 'Studio' in blocks and 'Hall 0' not in blocks
    festival.press('right')
    assert selected()['title'] == 'Flash'
    assert selected()['description'] == 'Studio'
    festival.press('left')
    assert selected()['title'] == 'Lunch'


def test_guid_preserves_recording_details_and_unmatched_talks(festival):
    festival.events[0]['guid'] = 'evening'
    festival.responses[festival.events[0]['url']] = dict(recordings=[
        dict(recording_url='lunch.webm', mime_type='video/webm')])
    festival.browse()
    festival.open()
    opening, lunch, night = festival.talks.items
    assert opening.label == '10:00  Opening'
    assert lunch.label == '22:30  Lunch'
    assert lunch.properties['thumb'] == 'art0.jpg'
    assert lunch.properties['description'] == 'Hall, 75 min\nBring a sandwich.'
    festival.press('up')
    festival.press('ok')
    assert festival.resolved == ['lunch.webm']


@pytest.mark.parametrize('identifier', [
    b'<code>ABC123</code>',
    b'<url>https://example.org/demo/talk/ABC123/</url>',
])
def test_pretalx_code_with_different_guids(festival, identifier):
    festival.document = festival.document.replace(
        b'<duration>', identifier + b'<duration>')
    festival.events[3].update(guid='other',
                              link='https://example.org/demo/talk/ABC123/?x=1')
    festival.responses[festival.events[3]['url']] = dict(recordings=[
        dict(recording_url='archive.webm', mime_type='video/webm')])
    festival.browse()
    festival.open()
    assert festival.talks.items[2].label == '22:30  Archive'
    festival.press('up')
    festival.press('ok')
    assert festival.resolved == ['archive.webm']


@pytest.mark.parametrize('guids,codes,second', [
    (['evening', 'evening'], ['', ''], b'guid="night"'),
    (['evening', 'other'], ['', 'ABC123'], b'guid="night"'),
    (['evening', 'other'], ['XYZ789', ''], b'guid="night"'),
    (['other', 'another'], ['ABC123', 'ABC123'], b'guid="night"'),
    (['other', 'another'], ['ABC123', ''], b'guid="night"><code>ABC123</code'),
    (['evening', 'other'], ['', ''], b'guid="evening"'),
    (['night', 'other'], ['ABC123', ''], b'guid="night"'),
    (['other', 'another'], ['', ''], b'guid="night"'),
])
def test_ambiguous_conflicting_or_title_only(festival, guids, codes, second):
    festival.document = festival.document.replace(
        b'guid="night"', second).replace(
        b'<duration>', b'<code>ABC123</code><duration>')
    for recording, guid, code in zip(festival.events, guids, codes):
        recording.update(title='Evening', guid=guid,
                         link='https://example.org/demo/talk/' + code)
    festival.browse()
    festival.open()
    assert [item.label for item in festival.talks.items] == [
        '10:00  Evening', '12:15  Evening',
        '22:30  Evening  No recording', '00:15  Night  No recording']


@pytest.mark.parametrize('failure', [
    requests.Timeout(), requests.ConnectionError(), 503, b'<broken',
    b'<html/>', b'<!DOCTYPE schedule [<!ENTITY x SYSTEM "urn:missing">]>'
    b'<schedule><day date="2026-02-01"><room><event><title>&x;</title>'
    b'<date>2026-02-01T12:00</date></event></room></day></schedule>',
])
def test_failed_schedule_keeps_recordings(festival, failure):
    if isinstance(failure, int):
        festival.status = failure
    else:
        festival.document = failure
    festival.browse()
    festival.open()
    assert [item.label for item in festival.talks.items] == [
        '10:00  Opening', '12:15  Lunch']


def test_empty_programme_explains_failure(festival):
    festival.events.clear()
    festival.document = b'<schedule/>'
    festival.browse()
    festival.open()
    festival.dialog.ok.assert_called_once_with(
        'Programme',
        'No scheduled sessions or dated recordings are available.')


def test_incomplete_sessions_do_not_hide_recordings(festival):
    festival.events[0]['guid'] = 'evening'
    festival.document = b'''
        <schedule><day date="2026-02-01" start="2026-02-01T09:00:00+02:00">
          <room name="Hall">
            <event guid="evening"><date>bad</date>
              <title>Invalid</title></event>
            <event><date>2026-02-01T16:30:00+02:00</date></event>
            <event><start>00:05</start><duration>bad</duration>
              <title>Late</title><abstract>After midnight</abstract></event>
          </room>
        </day></schedule>'''
    festival.browse()
    festival.open()
    assert [item.label for item in festival.talks.items] == [
        '10:00  Opening', '12:15  Lunch', '00:05  Late  No recording',
        '00:15  Closing']
    assert festival.talks.items[2].properties['description'] == (
        'Hall\nAfter midnight')
