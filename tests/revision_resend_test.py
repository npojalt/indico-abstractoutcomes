# This file is part of the Abstract Outcomes plugin for Indico.
# Copyright (C) 2026 Adam Jenkins
#
# The Abstract Outcomes plugin is free software; you can redistribute
# it and/or modify it under the terms of the MIT License;
# see the LICENSE file for more details.

import pytest

from indico.modules.events.abstracts.models.abstracts import Abstract
from indico.modules.events.contributions.models.fields import ContributionField
from indico.modules.events.features.util import set_feature_enabled
from indico.modules.events.models.events import EventType
from indico.modules.events.tracks.models.tracks import Track

from indico_abstractoutcomes import contract
from indico_abstractoutcomes.logic import (active_statuses, last_resends, post_message, resend, resend_options,
                                           revisable_fields, set_status, submit_revision)
from indico_abstractoutcomes.models.outcomes import MessageRole, ResendLog, ResendTarget
from indico_abstractoutcomes.plugin import AbstractOutcomesPlugin


pytestmark = pytest.mark.usefixtures('request_context')


@pytest.fixture
def setup(db, dummy_event, dummy_user, create_user):
    dummy_event.type_ = EventType.conference
    set_feature_enabled(dummy_event, 'abstracts', True)
    set_feature_enabled(dummy_event, 'abstractoutcomes', True)
    track = Track(event=dummy_event, title='Pedagogy')
    abstract = Abstract(event=dummy_event, title='Extensive reading', friendly_id=7, submitter=dummy_user,
                        description='Original text')
    abstract.submitted_for_tracks = abstract.reviewed_for_tracks = {track}
    convener = create_user(401, first_name='Connie', last_name='Vener', email='convener@example.com')
    db.session.add_all([track, abstract])
    db.session.flush()
    dummy_event.update_principal(convener, add_permissions={'track_convener'})
    track.update_principal(convener, add_permissions={'convene'})
    keywords = ContributionField(event=dummy_event, title='Keywords', field_type='text', is_active=True)
    institution = ContributionField(event=dummy_event, title='Institution', field_type='text', is_active=True)
    db.session.add_all([keywords, institution])
    db.session.flush()
    abstract.set_custom_field(keywords.id, 'reading')
    abstract.set_custom_field(institution.id, 'Somewhere University')
    db.session.flush()
    return abstract, dummy_user, convener, keywords, institution


@pytest.fixture
def no_mail(monkeypatch):
    sent = []
    monkeypatch.setattr('indico_abstractoutcomes.notifications.send_email', lambda email, *a, **kw: sent.append(email))
    return sent


def test_revision_changes_only_the_fields_allowed(setup, dummy_event):
    abstract, author, convener, keywords, institution = setup
    AbstractOutcomesPlugin.event_settings.set(dummy_event, 'revisable_fields', [keywords.id])
    assert revisable_fields(dummy_event) == [keywords]
    set_status(abstract, active_statuses(dummy_event)[0], convener, 'Add keywords.')
    submit_revision(abstract, author, abstract.title, 'New text', '',
                    custom_fields_data={f'custom_{keywords.id}': 'reading, fluency',
                                        f'custom_{institution.id}': 'Changed'})
    values = {fv.contribution_field: fv.data for fv in abstract.field_values}
    assert values == {keywords: 'reading, fluency', institution: 'Somewhere University'}


def test_revision_tells_the_other_plugins(setup, dummy_event):
    abstract, author, convener, __, __ = setup
    heard = []

    def _receiver(sender, user, **kwargs):
        heard.append((sender, user))
        return 2

    contract.revision_submitted.connect(_receiver)
    try:
        set_status(abstract, active_statuses(dummy_event)[0], convener, 'Please shorten it.')
        submit_revision(abstract, author, 'Shorter', 'Short text', 'Done.')
    finally:
        contract.revision_submitted.disconnect(_receiver)
    assert heard == [(abstract, author)]


def test_resend_offers_what_each_side_last_got(setup, dummy_event, no_mail):
    abstract, author, convener, __, __ = setup
    assert resend_options(abstract) == {}
    status = set_status(abstract, active_statuses(dummy_event)[0], convener, 'Please shorten it.')
    post_message(abstract, convener, MessageRole.committee, 'Internal note', committee_only=True)
    assert resend_options(abstract) == {ResendTarget.authors: status}
    reply = post_message(abstract, author, MessageRole.author, 'Will do.')
    assert resend_options(abstract) == {ResendTarget.authors: status, ResendTarget.committee: reply}
    assert resend(abstract, ResendTarget.authors, convener) == 1
    assert resend(abstract, ResendTarget.committee, convener) == 1
    assert len(no_mail) == 2
    assert no_mail[0]['subject'] == '[Indico] Reminder: Abstract #7: Minor revisions requested'
    logs = last_resends(abstract)
    assert {t: (e.recipients, e.sent_by) for t, e in logs.items()} == {ResendTarget.authors: (1, convener),
                                                                     ResendTarget.committee: (1, convener)}


def test_reviewer_reminders_go_through_the_contract(setup, dummy_event, no_mail):
    abstract, __, convener, __, __ = setup
    assert resend(abstract, ResendTarget.reviewers, convener) == 0

    def _status(sender, **kwargs):
        return {'outstanding': 2}

    def _remind(sender, user, **kwargs):
        return 2

    contract.review_status.connect(_status)
    contract.remind_reviewers.connect(_remind)
    try:
        assert ResendTarget.reviewers in resend_options(abstract)
        assert resend(abstract, ResendTarget.reviewers, convener) == 2
    finally:
        contract.review_status.disconnect(_status)
        contract.remind_reviewers.disconnect(_remind)
    assert ResendLog.query.filter_by(abstract=abstract, target=ResendTarget.reviewers).one().recipients == 2


def test_committee_email_is_sent_once_per_language(setup, create_user, monkeypatch, no_mail):
    from indico_abstractoutcomes import notifications
    abstract, author, __, __, __ = setup
    track = next(iter(abstract.reviewed_for_tracks))
    second = create_user(402, first_name='Kenji', last_name='Sato', email='kenji@example.com')
    second.settings.set('lang', 'ja_JP')
    abstract.event.update_principal(second, add_permissions={'track_convener'})
    track.update_principal(second, add_permissions={'convene'})
    locales = []
    real_force_locale = notifications.force_locale

    def _spy(locale, **kwargs):
        locales.append(locale)
        return real_force_locale(locale, **kwargs)

    monkeypatch.setattr(notifications, 'force_locale', _spy)
    message = post_message(abstract, author, MessageRole.author, 'A question.')
    assert notifications.notify_committee(message) == 2
    # Each language gets its own email, rendered in that language, and nobody gets two.
    assert sorted(locales, key=str) == sorted([None, 'ja_JP'], key=str)
    assert sorted(sorted(email['bcc']) for email in no_mail) == [['convener@example.com'], ['kenji@example.com']]
