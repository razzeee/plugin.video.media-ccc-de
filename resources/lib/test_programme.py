# coding: utf-8
import json
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from xml.etree import ElementTree

import pytest
import requests

from . import http


class Item:
    def __init__(self, label='', path='', offscreen=False):
        self.label = label
        self.path = path
        self.properties = {}
        self.setProperty = self.properties.__setitem__
        self.setArt = self.properties.update
        self.setInfo = self.addStreamInfo = Mock()


class TalkList:
    def setVisible(self, visible):
        self.visible = visible

    def reset(self):
        self.items = []
        self.position = 0

    def addItems(self, items):
        self.items.extend(items)

    def getSelectedPosition(self):
        return self.position

    def selectItem(self, index):
        self.position = index


@pytest.fixture
def conference(monkeypatch):
    events = [
        dict(title='Lunch', date='2026-02-01T12:15:00+02:00',
             persons=['Ada', 'Sam'], original_language='eng',
             description='Bring a sandwich.'),
        dict(title='Opening', date='2026-02-01T10:00:00+02:00'),
        dict(title='Closing', date='2026-02-02T00:15:00.000+02:00'),
        dict(title='Archive', date=None, release_date='2026-03-01T10:00:00Z'),
    ]
    for i, event in enumerate(events):
        event.update(url=http.BASE_URL + 'events/' + str(i),
                     thumb_url='art%d.jpg' % i)
    responses = {
        http.BASE_URL + 'conferences/demo': dict(events=events),
        http.RELIVE_URL: [dict(project='demo', index_url='//example.org')],
    }

    def get(url):
        return SimpleNamespace(json=lambda: responses[url])

    monkeypatch.setattr(http.requests, 'get', get)
    views = []
    monkeypatch.setattr(http.requests, 'post',
                        lambda url, data: views.append((url, data)))
    directory = {}
    routes = {}

    def url_for(route, **params):
        url = 'plugin://demo/%s/%s' % (route.__name__,
                                       next(iter(params.values())))
        routes[url] = lambda: route(**params)
        return url

    def add(handle, url, item, folder):
        directory[item.label] = url

    plugin = SimpleNamespace(handle=1, route=lambda path: lambda fn: fn,
                             url_for=url_for)
    monkeypatch.setitem(sys.modules, 'routing', SimpleNamespace(
        Plugin=lambda: plugin))
    resolved = []
    monkeypatch.setitem(sys.modules, 'xbmcplugin', Mock(
        addDirectoryItem=add, getSetting=lambda handle, key: '1',
        setResolvedUrl=lambda handle, ok, item: resolved.append(item.path)))
    monkeypatch.setitem(sys.modules, 'xbmc', SimpleNamespace(
        Player=lambda: SimpleNamespace(play=lambda url: routes[url]())))
    root = Path(__file__).parents[2]
    tv = SimpleNamespace(events=events, directory=directory, talks=TalkList())
    tv.views, tv.resolved, tv.responses = views, resolved, responses
    tv.grid = []

    class Window:
        def __init__(self, filename, path, skin, resolution):
            xml = Path(path) / 'resources/skins' / skin / resolution / filename
            self.controls = {}
            skin = ElementTree.parse(xml)
            self.default = int(skin.findtext('defaultcontrol'))
            for control in skin.iter('control'):
                if control.get('type') == 'list':
                    self.controls[int(control.get('id'))] = tv.talks
                if control.get('type') == 'button':
                    self.controls[int(control.get('id'))] = SimpleNamespace(
                        setVisible=Mock(),
                        setLabel=lambda label: setattr(tv, 'day', label))

        def addControls(self, controls):
            tv.grid.extend(controls)

        def removeControls(self, controls):
            for control in controls:
                tv.grid.remove(control)

        def getControl(self, id):
            return self.controls[id]

        def setFocus(self, control):
            tv.focus = control

        def getFocusId(self):
            return next(i for i, control in self.controls.items()
                        if control is tv.focus)

        def doModal(self):
            tv.window = self
            tv.talks.reset()
            self.setFocus(self.getControl(self.default))
            assert tv.focus is not tv.talks or tv.talks.items
            self.onInit()

        def close(self):
            tv.window = None

    def press(key):
        if key in ('down', 'up') and tv.focus is tv.talks:
            tv.talks.position += 1 if key == 'down' else -1
            return
        if key == 'ok':
            tv.window.onClick(tv.window.getFocusId())
        else:
            actions = {'left': 1, 'right': 2, 'up': 3, 'down': 4,
                       'page up': 5, 'page down': 6, 'back': 92}
            tv.window.onAction(SimpleNamespace(getId=lambda: actions[key]))

    tv.press = press
    tv.dialog = Mock()

    def block(x, y, width, height, label, **kwargs):
        return SimpleNamespace(x=x, y=y, width=width, label=label)

    monkeypatch.setitem(sys.modules, 'xbmcgui', Mock(
        ControlLabel=block, ControlImage=block,
        ListItem=Item, WindowXML=Window, Dialog=lambda: tv.dialog))
    monkeypatch.setitem(sys.modules, 'xbmcaddon', SimpleNamespace(
        Addon=lambda: SimpleNamespace(getAddonInfo=lambda key: str(root))))
    monkeypatch.delitem(sys.modules, 'resources.lib.programme_window',
                        raising=False)
    addon = runpy.run_path(str(root / 'addon.py'))
    tv.browse = lambda: addon['show_conference']('demo')
    tv.open = lambda: routes[directory['Programme']]()
    return tv


@pytest.fixture
def scheduled(conference, monkeypatch):
    conference.schedule_url = 'https://example.org/schedule'
    data = conference.responses[http.BASE_URL + 'conferences/demo']
    data['schedule_url'] = conference.schedule_url
    conference.requests = []
    conference.status = 200
    get = requests.get

    def fetch(url, timeout=None, stream=False):
        if url != conference.schedule_url:
            return get(url)
        conference.requests.append(timeout)
        content = conference.document
        if isinstance(content, Exception):
            raise content
        if not isinstance(content, bytes):
            content = json.dumps(content).encode()
        response = requests.Response()
        response.status_code = conference.status
        response._content = content
        response._content_consumed = True
        return response

    monkeypatch.setattr(requests, 'get', fetch)
    return conference


def test_programme_requires_event_time(conference):
    conference.browse()
    assert list(conference.directory) == [
        'Programme', 'Archive', 'Closing', 'Lunch', 'Opening',
        'ReLive (unreleased)']
    conference.directory.clear()
    conference.events[0]['date'] = '2026-02-02'
    conference.events[1]['date'] = 'invalid'
    del conference.events[2]['date']
    conference.browse()
    assert list(conference.directory) == [
        'Archive', 'Closing', 'Lunch', 'Opening', 'ReLive (unreleased)']


def test_agenda_shows_local_times_and_details(conference):
    conference.events[0]['tags'] = ['Demo', 'Hall 1']
    conference.browse()
    conference.open()
    assert conference.talks.visible
    assert conference.day == '2026-02-01'
    assert conference.focus is conference.talks
    opening, lunch = conference.talks.items
    assert opening.label == '10:00  Opening'
    assert lunch.label == '12:15  Lunch'
    assert lunch.properties['title'] == 'Lunch'
    assert lunch.properties['speakers'] == 'Ada, Sam'
    assert lunch.properties['language'] == 'eng'
    assert lunch.properties['description'] == 'Bring a sandwich.'
    assert lunch.properties['thumb'] == 'art0.jpg'


def test_room_grid_shows_parallel_recordings_and_breaks(conference):
    lunch, opening = conference.events[:2]
    opening.update(room='Hall 1', length=1800)
    lunch.update(room='Hall 1', date='2026-02-01T10:45:00+02:00', length=3600)
    conference.events.append(dict(opening, title='Workshop', room='Hall 2'))
    conference.browse()
    conference.open()
    assert not conference.talks.visible
    blocks = {b.label: b for b in conference.grid}
    assert blocks['Hall 1'].y < blocks['Hall 2'].y
    assert blocks['10:00'].x < blocks['11:00'].x
    assert blocks['Opening'].x == blocks['Workshop'].x
    assert blocks['Opening'].y == blocks['Lunch'].y
    assert blocks['Opening'].x + blocks['Opening'].width < blocks['Lunch'].x
    assert blocks['Opening'].width * 2 <= blocks['Lunch'].width


def test_grid_tracks_time_and_scrolls_to_the_selected_room(conference):
    lunch, opening = conference.events[:2]
    opening.update(room='Hall 1', length=1800)
    lunch.update(room='Hall 1', length=300)
    conference.events.extend([
        dict(opening, room='Hall 2', title='Early'),
        dict(lunch, room='Hall 2', title='Parallel',
             date='2026-02-01T11:00:00+02:00', length=5400),
        dict(lunch, room='Hall 2', title='Later',
             date='2026-02-01T12:25:00+02:00'),
        dict(opening, room=None, title='Mystery', length=None),
    ])
    conference.browse()
    conference.open()

    def selected():
        return conference.talks.items[conference.talks.position].label

    conference.press('right')
    assert selected() == '12:15  Lunch'
    assert '12:00' in [b.label for b in conference.grid]
    conference.press('left')
    assert selected() == '10:00  Opening'
    conference.press('right')
    conference.press('down')
    assert selected() == '11:00  Parallel'
    conference.press('down')
    assert selected() == '10:00  Mystery'
    conference.press('up')
    assert selected() == '10:00  Early'


def test_grid_preserves_visible_times_after_playback(conference):
    lunch, opening = conference.events[:2]
    opening.update(room='Hall 1', length=2700)
    lunch.update(room='Hall 1', date='2026-02-01T11:00:00+02:00', length=300)
    conference.responses[http.BASE_URL + 'events/0'] = dict(recordings=[
        dict(recording_url='lunch.mp4')])
    conference.browse()
    conference.open()
    conference.press('right')
    conference.press('ok')
    conference.window.onInit()
    assert '10:00' in [b.label for b in conference.grid]
    assert conference.talks.position == 1


def test_missing_optional_metadata(conference):
    del conference.events[1]['thumb_url']
    conference.events[1]['persons'] = None
    conference.events[1]['length'] = None
    conference.events[3]['date'] = 123
    conference.browse()
    conference.open()
    assert conference.talks.items[0].label == '10:00  Opening'


def test_grid_playback_and_day_selector(conference):
    conference.events[1]['room'] = 'Saal 1'
    conference.responses[http.BASE_URL + 'events/0'] = dict(recordings=[
        dict(recording_url='lunch.mp4')])
    conference.browse()
    conference.open()
    conference.press('down')
    assert 'Unknown room' in [b.label for b in conference.grid]
    conference.press('ok')
    assert conference.resolved == ['lunch.mp4']
    conference.window.onInit()
    assert conference.talks.position == 1
    conference.press('up')
    conference.press('up')
    conference.dialog.select.return_value = 1
    conference.press('ok')
    assert conference.day == '2026-02-02'
    assert conference.talks.visible
    assert not conference.grid
    conference.press('page up')
    assert conference.grid
    conference.press('back')
    assert conference.window is None


def test_grid_keeps_unrecorded_talk_selectable(conference):
    conference.events[0]['room'] = 'Saal 1'
    del conference.events[0]['url']
    conference.browse()
    assert list(conference.directory) == [
        'Programme', 'Archive', 'Closing', 'Opening', 'ReLive (unreleased)']
    conference.open()
    conference.press('up')
    conference.press('ok')
    assert not conference.resolved
    assert conference.talks.items[conference.talks.position].properties[
        'status'] == 'No recording'


def test_switch_days_and_return_to_conference(conference):
    conference.browse()
    conference.open()
    conference.press('page down')
    assert conference.day == '2026-02-02'
    assert [t.label for t in conference.talks.items] == ['00:15  Closing']
    conference.press('page up')
    assert conference.day == '2026-02-01'
    conference.focus = next(control for control in
                            conference.window.controls.values()
                            if control is not conference.talks)
    conference.dialog.select.return_value = 1
    conference.press('ok')
    assert conference.day == '2026-02-02'
    assert conference.focus is conference.talks
    conference.press('back')
    assert conference.window is None


def test_play_selected_talk_and_resume(conference):
    conference.responses[http.BASE_URL + 'events/0'] = dict(recordings=[
        dict(recording_url='sd.mp4', high_quality=False),
        dict(recording_url='hd.webm', mime_type='video/webm')])
    conference.browse()
    conference.open()
    conference.press('down')
    conference.press('up')
    conference.press('down')
    conference.press('ok')
    assert conference.resolved == ['hd.webm']
    assert conference.views == [(http.BASE_URL + 'recordings/count',
                                 dict(event_id='0', src='hd.webm'))]
    conference.window.onInit()
    assert conference.focus is conference.talks
    assert conference.talks.position == 1
