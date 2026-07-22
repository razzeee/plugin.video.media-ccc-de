# coding: utf-8
from __future__ import print_function, division, absolute_import

import importlib
import sys
import types

import pytest


class Item(object):
    def __init__(self, label='', path=None):
        self.label = label
        self.path = path
        self.art = {}
        self.info = {}
        self.properties = {}
        self.streams = []

    def setLabel2(self, label):
        self.label2 = label

    def setArt(self, art):
        self.art = art

    def setProperty(self, key, value):
        self.properties[key] = value

    def setInfo(self, kind, info):
        self.info = info

    def addStreamInfo(self, kind, info):
        self.streams.append(info)


@pytest.fixture
def addon(monkeypatch):
    calls = {'items': [], 'ended': 0, 'resolved': [], 'sorts': []}

    class Plugin(object):
        handle = 1

        def route(self, path):
            return lambda function: function

        def url_for(self, function, **kwargs):
            parts = ['plugin://' + function.__name__]
            parts.extend('%s=%s' % item for item in sorted(kwargs.items()))
            return '&'.join(parts)

    routing = types.ModuleType('routing')
    routing.Plugin = Plugin
    gui = types.ModuleType('xbmcgui')
    gui.ListItem = Item
    plugin = types.ModuleType('xbmcplugin')
    plugin.SORT_METHOD_LABEL = 1
    plugin.SORT_METHOD_DATE = 2
    plugin.SORT_METHOD_VIDEO_RUNTIME = 3
    plugin.getSetting = lambda handle, name: '0'
    plugin.addDirectoryItem = lambda handle, url, item, folder: calls[
        'items'].append((url, item, folder))
    plugin.endOfDirectory = lambda handle: calls.__setitem__(
        'ended', calls['ended'] + 1)
    plugin.setResolvedUrl = lambda handle, ok, item: calls[
        'resolved'].append((ok, item))
    plugin.setContent = lambda *args: None
    plugin.addSortMethod = lambda handle, method: calls['sorts'].append(method)
    xbmc = types.ModuleType('xbmc')
    monkeypatch.setitem(sys.modules, 'routing', routing)
    monkeypatch.setitem(sys.modules, 'xbmcgui', gui)
    monkeypatch.setitem(sys.modules, 'xbmcplugin', plugin)
    monkeypatch.setitem(sys.modules, 'xbmc', xbmc)
    sys.modules.pop('addon', None)
    sys.modules.pop('resources.lib.settings', None)
    module = importlib.import_module('addon')
    module._calls = calls
    return module


def test_root_includes_popular_talks(addon, monkeypatch):
    monkeypatch.setattr(addon, 'get_index_data', lambda: [])
    addon.show_dir()
    assert [item.label for url, item, folder in addon._calls['items']] == [
        'Live Streaming', 'Popular Talks']


def test_popular_full_page_and_empty_page(addon, monkeypatch):
    raw = {'guid': 'guid-1', 'title': 'Talk'}
    monkeypatch.setattr(addon.graphql, 'popular',
                        lambda first, offset: [raw] * first)
    addon.show_popular('0')
    assert addon._calls['items'][-1][1].label == 'Next page'

    addon._calls['items'][:] = []
    monkeypatch.setattr(addon.graphql, 'popular',
                        lambda first, offset: [])
    addon.show_popular('50')
    assert addon._calls['items'][0][1].label == 'No talks found'
    assert addon._calls['items'][0][2] is False
