# coding: utf-8
from __future__ import print_function, division, absolute_import

import runpy
from unittest.mock import Mock, patch

import pytest

from . import kodi
from .stream import Room, Streams
from .testdata import getfile


DATA = list((quality, format, quality == 'hd', dash)
    for quality in ('hd', 'sd')
    for format in ('mp4', 'webm')
    for dash in (True, False))


def test_conferences():
    s = Streams(SampleJson)
    assert len(s.conferences) == 3
    assert s.conferences[0].slug == "eh17"
    assert s.conferences[0].name == "Easterhegg 2017"
    assert s.conferences[2].slug == "dashconf"
    assert s.conferences[2].name == "DASHconf"


def test_rooms():
    s = Streams(SampleJson)
    c = s.conferences[0]
    assert len(c.rooms) == 3
    assert c.rooms[0].slug == "vortragssaal"
    assert c.rooms[0].display == u"Für die Glupscher: Vortragssaal"
    assert c.rooms[0].art == {
        'thumb': 'http://streaming.media.ccc.de/thumbs/s6.png'
    }


def test_room_art():
    room = {'slug': 's1', 'display': 'Hall 1', 'streams': []}
    assert Room(room).art == {}
    thumb = 'https://cdn.c3voc.de/thumbnail/s1/thumb.jpeg'
    poster = 'https://cdn.c3voc.de/thumbnail/s1/poster.jpeg'
    room.update(thumb=None, poster=poster)
    assert Room(room).art == {'poster': poster}
    art = {'thumb': thumb, 'poster': poster}
    assert Room(dict(room, **art)).art == art


@pytest.mark.parametrize('quality,format,hd,dash', DATA)
def test_streams(quality, format, hd, dash):
    s = Streams(SampleJson)
    c = s.conferences[0]
    r = c.rooms[0]
    assert len(r.streams) == 6
    streams = r.streams_sorted(quality, format, dash)
    assert len(streams) == 4
    preferred = streams[0]
    assert preferred.type == 'video'
    assert preferred.hd is hd
    assert preferred.format == format
    assert preferred.translated is False


@pytest.mark.parametrize('quality,format,hd,prefer_dash', DATA)
def test_streams_multiple_translations(quality, format, hd, prefer_dash):
    s = Streams(SampleJson)
    c = s.conferences[1]
    r = c.rooms[0]
    assert len(r.streams) == 25
    streams = r.streams_sorted(quality, format, prefer_dash)
    assert len(streams) == 13

    if prefer_dash:
        dash = streams[0]
        native = streams[1]
        trans1 = streams[2]
        trans2 = streams[3]
    else:
        native = streams[0]
        trans1 = streams[1]
        trans2 = streams[2]
        dash = streams[-1]

    assert native.hd is hd
    assert native.format == format
    assert native.translated is False

    assert trans1.hd is hd
    assert trans1.format == format
    assert trans1.translated is True

    assert trans2.hd is hd
    assert trans2.format == format
    assert trans2.translated is True

    assert dash.type == 'dash'
    assert dash.hd is None
    assert dash.format == 'dash'
    assert dash.translated is False


@pytest.mark.parametrize('quality,format,hd,dash', DATA)
def test_dash_only(quality, format, hd, dash):
    s = Streams(SampleJson)
    c = s.conferences[2]
    r = c.rooms[0]
    assert len(r.streams) == 5
    streams = r.streams_sorted(quality, format, dash)
    assert len(streams) == 1
    preferred = streams[0]
    assert preferred.type == 'dash'
    assert preferred.hd is None
    assert preferred.format == 'dash'
    assert preferred.translated is False


@pytest.mark.parametrize('enabled,installed,notification', [
    (True, True, None),
    (False, True, 'WARN: 30122'),
    (False, False, 'ERR: 30123'),
])
def test_live_dash(monkeypatch, recwarn, enabled, installed, notification):
    streams = Streams(SampleJson)
    mixed, dash_only = streams.conferences[1:]
    streams.conferences = [mixed, dash_only]
    xbmc = Mock()
    xbmc.getCondVisibility.side_effect = {
        'System.AddonIsEnabled(inputstream.adaptive)': enabled,
        'System.HasAddon(inputstream.adaptive)': installed,
    }.__getitem__
    xbmc.getInfoLabel.return_value = '22.0'
    monkeypatch.setattr(kodi, 'xbmc', xbmc)
    addon = Mock()
    addon.Addon.return_value.getLocalizedString.side_effect = str
    monkeypatch.setattr(kodi, 'xbmcaddon', addon, raising=False)
    plugin = Mock()
    settings = Mock()
    settings.get_quality.return_value = 'sd'
    settings.get_format.return_value = 'mp4'
    settings.prefer_dash.return_value = True
    monkeypatch.setattr('resources.lib.settings', settings, raising=False)
    http = Mock()
    http.fetch_live.return_value = streams
    monkeypatch.setattr('resources.lib.http', http, raising=False)
    routing = Mock()
    routing.Plugin.return_value.route.return_value = lambda func: func
    with patch.dict('sys.modules', routing=routing, xbmcgui=Mock(),
                    xbmcplugin=plugin):
        runpy.run_module('addon')['show_live']()

    urls = [call.args[1] for call in plugin.addDirectoryItem.call_args_list]
    if enabled:
        assert urls == [conf.rooms[0].streams_sorted('sd', 'mp4', True)[0].url
                        for conf in streams.conferences]
        assert not recwarn
    else:
        fallback = mixed.rooms[0].streams_sorted('sd', 'mp4')
        assert urls == [stream.url for stream in fallback[:3]]
        assert [str(w.message) for w in recwarn] == [notification]


SampleJson = getfile('stream_v2.json')
