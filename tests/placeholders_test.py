# This file is part of the Abstract Outcomes plugin for Indico.
# Copyright (C) 2026 Adam Jenkins
#
# The Abstract Outcomes plugin is free software; you can redistribute
# it and/or modify it under the terms of the MIT License;
# see the LICENSE file for more details.

import pytest

from indico.core.plugins import url_for_plugin
from indico.modules.events.abstracts.models.abstracts import Abstract
from indico.modules.events.abstracts.models.reviews import AbstractAction, AbstractReview
from indico.modules.events.features.util import set_feature_enabled
from indico.modules.events.models.events import EventType
from indico.modules.events.tracks.models.tracks import Track

from indico_abstractoutcomes import contract
from indico_abstractoutcomes.logic import active_statuses, reviewer_number
from indico_abstractoutcomes.placeholders import render_status_message, reviewer_comments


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
    reviewers = [create_user(410 + i, first_name=f'Rev{i}', last_name='Iewer', email=f'rev{i}@example.com')
                 for i in range(3)]
    db.session.add_all([track, abstract])
    db.session.flush()
    return abstract, track, reviewers


def _review(abstract, track, user, comment):
    abstract.reviews.append(AbstractReview(user=user, track=track, proposed_action=AbstractAction.accept,
                                           comment=comment))


def test_template_is_filled_in_for_the_abstract(setup, dummy_event):
    abstract, track, (first, second, __) = setup
    _review(abstract, track, first, 'Tighten the method section.')
    _review(abstract, track, second, '')  # nothing to pass on
    status = active_statuses(dummy_event)[0]
    status.author_title = 'Small changes needed'
    status.message_template = ('#{abstract_id} "{abstract_title}" in {track} for {event_title}: {status}.\n\n'
                               '{reviewer_comments}\n\n{committee_name}\n{discussion_url}')
    message = render_status_message(status, abstract)
    number = reviewer_number(abstract, first)
    assert message.startswith(f'#7 "Extensive reading" in Pedagogy for {dummy_event.title}: Small changes needed.')
    assert f'Reviewer {number}:\nTighten the method section.' in message
    assert 'Rev0' not in message  # never a reviewer's name
    assert 'Review Committee' in message
    assert message.endswith(url_for_plugin('abstractoutcomes.discussion', abstract, _external=True))
    assert '{' not in message


def test_status_without_a_template_starts_blank(setup, dummy_event):
    abstract = setup[0]
    status = active_statuses(dummy_event)[0]
    assert status.message_template == ''
    assert render_status_message(status, abstract) == ''


def test_comments_follow_reviewer_numbers(setup):
    abstract, track, reviewers = setup
    for reviewer, text in zip(reviewers, ('first', 'second', 'third'), strict=True):
        _review(abstract, track, reviewer, text)
    numbers = {reviewer_number(abstract, r): text for r, text in zip(reviewers, ('first', 'second', 'third'),
                                                                     strict=True)}
    expected = '\n\n'.join(f'Reviewer {n}:\n{numbers[n]}' for n in sorted(numbers))
    assert reviewer_comments(abstract) == expected


def test_with_review_assignment_only_current_reviewers_count_and_recommendations_stay_private(setup):
    abstract, track, (kept, dropped, __) = setup
    _review(abstract, track, kept, '[Recommendation: Reject]\n\nThe sample is too small.')
    _review(abstract, track, dropped, 'Excluded from judging.')

    def _assigned(sender, **kwargs):
        return {kept}

    contract.assigned_reviewers.connect(_assigned)
    try:
        comments = reviewer_comments(abstract)
    finally:
        contract.assigned_reviewers.disconnect(_assigned)
    assert comments.endswith(':\nThe sample is too small.')
    assert 'Recommendation' not in comments
    assert 'Excluded' not in comments


def test_html_is_not_escaped(setup, dummy_event):
    abstract, track, (first, __, __) = setup
    abstract.title = 'Q&A <in> class'
    _review(abstract, track, first, 'Use "quotes" & <tags>.')
    status = active_statuses(dummy_event)[0]
    status.message_template = '{abstract_title}\n{reviewer_comments}'
    message = render_status_message(status, abstract)
    assert message.startswith('Q&A <in> class\n')
    assert message.endswith('Use "quotes" & <tags>.')
