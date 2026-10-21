# This file is part of the Abstract Outcomes plugin for Indico.
# Copyright (C) 2026 Adam Jenkins
#
# The Abstract Outcomes plugin is free software; you can redistribute
# it and/or modify it under the terms of the MIT License;
# see the LICENSE file for more details.

from indico.core.plugins import WPJinjaMixinPlugin
from indico.modules.events.management.views import WPEventManagement
from indico.modules.events.views import WPConferenceDisplayBase


class WPOutcomesDisplay(WPJinjaMixinPlugin, WPConferenceDisplayBase):
    menu_entry_plugin = 'abstractoutcomes'
    menu_entry_name = 'list'


class WPOutcomesMine(WPJinjaMixinPlugin, WPConferenceDisplayBase):
    menu_entry_plugin = 'abstractoutcomes'
    menu_entry_name = 'mine'


class WPOutcomesSettings(WPJinjaMixinPlugin, WPEventManagement):
    sidemenu_option = 'abstractoutcomes'
