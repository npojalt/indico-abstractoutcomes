# This file is part of the Abstract Outcomes plugin for Indico.
# Copyright (C) 2026 Adam Jenkins
#
# The Abstract Outcomes plugin is free software; you can redistribute
# it and/or modify it under the terms of the MIT License;
# see the LICENSE file for more details.

from flask import session
from sqlalchemy import event as sa_event

from indico.core import signals
from indico.core.db import db
from indico.core.plugins import IndicoPlugin, url_for_plugin
from indico.modules.events.abstracts.models.abstracts import Abstract
from indico.modules.events.features.base import EventFeature
from indico.modules.events.layout.util import MenuEntryData
from indico.web.menu import SideMenuItem

from indico_abstractoutcomes import _, contract, placeholders
from indico_abstractoutcomes.blueprint import blueprint


#: The event feature this plugin is gated behind. Also used by `blueprint.py`.
FEATURE_NAME = 'abstractoutcomes'

_state_listener_installed = False


def _on_state_set(abstract, value, oldvalue, initiator):
    # A plain SQLAlchemy listener, because core only signals withdrawals:
    # `judge_abstract` sets the state without telling anyone. It runs in the
    # middle of core changing the row -- `judge_abstract` has already set the
    # judge but not yet the state, which a check constraint forbids -- so
    # nothing in here may trigger an autoflush.
    if value == oldvalue:
        return
    with db.session.no_autoflush:
        if abstract.event is None or not abstract.event.has_feature(FEATURE_NAME):
            return
        from indico_abstractoutcomes.logic import clear_on_final_state
        clear_on_final_state(abstract, value)


class AbstractOutcomesPlugin(IndicoPlugin):
    """Abstract Outcomes

    Adds outcomes short of a decision -- Minor and Major Revisions Requested
    and any the organisers define -- and a discussion thread on each abstract
    between the committee, the reviewers and the authors, in which nobody but
    the committee learns who the reviewers are.
    """

    configurable = False

    default_event_settings = {
        'committee_label': '',
        'reviewers_can_post': False,
        'notify_committee': True,
        #: Ids of the custom abstract fields authors may change in a revision.
        'revisable_fields': [],
    }

    def init(self):
        global _state_listener_installed  # ruff: ignore[global-statement]
        super().init()
        self.connect(signals.event.get_feature_definitions, self._get_feature_definitions)
        self.connect(signals.menu.items, self._add_management_sidemenu_item, sender='event-management-sidemenu')
        self.connect(signals.event.sidemenu, self._add_display_sidemenu_items)
        self.connect(contract.discussion_url, self._discussion_url)
        self.connect(contract.outcome_label, self._outcome_label)
        self.connect(signals.core.get_placeholders, self._get_status_message_placeholders,
                     sender=placeholders.CONTEXT)
        if not _state_listener_installed:
            # No `active_history`: loading an expired old value would autoflush
            # before this listener could stop it. The old value is not needed.
            sa_event.listen(Abstract.state, 'set', _on_state_set)
            _state_listener_installed = True

    def get_blueprints(self):
        return blueprint

    def _get_status_message_placeholders(self, sender, **kwargs):
        yield from placeholders.PLACEHOLDERS

    def _get_feature_definitions(self, sender, **kwargs):
        return AbstractOutcomesFeature

    def _add_management_sidemenu_item(self, sender, event, **kwargs):
        if not event.has_feature(FEATURE_NAME) or not event.can_manage(session.user, permission='abstracts'):
            return
        return SideMenuItem('abstractoutcomes', _('Abstract outcomes'),
                            url_for_plugin('abstractoutcomes.settings', event), section='workflows', weight=18)

    def _add_display_sidemenu_items(self, sender, **kwargs):
        from indico_abstractoutcomes.access import can_see_list, has_discussions

        yield MenuEntryData(title=_('Abstract outcomes'), name='list', endpoint='abstractoutcomes.list',
                            position=8, visible=lambda event: (event.has_feature(FEATURE_NAME)
                                                               and can_see_list(event, session.user)))
        yield MenuEntryData(title=_('My abstract discussions'), name='mine', endpoint='abstractoutcomes.mine',
                            position=8, visible=lambda event: (event.has_feature(FEATURE_NAME)
                                                               and has_discussions(event, session.user)))

    def _discussion_url(self, abstract, **kwargs):
        if not abstract.event.has_feature(FEATURE_NAME):
            return None
        return url_for_plugin('abstractoutcomes.discussion', abstract)

    def _outcome_label(self, abstract, **kwargs):
        if not abstract.event.has_feature(FEATURE_NAME):
            return None
        outcome = abstract.abstractoutcomes_outcome
        return outcome.status.title if outcome else None


class AbstractOutcomesFeature(EventFeature):
    name = FEATURE_NAME
    friendly_name = _('Abstract outcomes & discussion')
    requires = {'abstracts'}
    description = _('Ask authors for minor or major revisions, define your own interim statuses, and discuss '
                    'abstracts with their authors without revealing who reviewed them.')

    @classmethod
    def is_allowed_for_event(cls, event):
        return event.type == 'conference'

    @classmethod
    def enabled(cls, event, cloning):
        from indico_abstractoutcomes.logic import seed_statuses
        seed_statuses(event)
