# This file is part of the Abstract Outcomes plugin for Indico.
# Copyright (C) 2026 Adam Jenkins
#
# The Abstract Outcomes plugin is free software; you can redistribute
# it and/or modify it under the terms of the MIT License;
# see the LICENSE file for more details.

import pytest

from indico.modules.events.abstracts.models.abstracts import Abstract, AbstractState
from indico.modules.events.abstracts.models.reviews import AbstractAction, AbstractReview
from indico.modules.events.abstracts.operations import judge_abstract
from indico.modules.events.features.util import set_feature_enabled
from indico.modules.events.models.events import EventType
from indico.modules.events.tracks.models.tracks import Track

from indico_abstractoutcomes import contract
from indico_abstractoutcomes.logic import (OutcomeError, active_statuses, can_submit_revision, clear_status,
                                           display_name, post_message, reviewer_number, seed_statuses, set_status,
                                           submit_revision, user_role, visible_messages)
from indico_abstractoutcomes.models.outcomes import MessageKind, MessageRole


@pytest.fixture
def setup(db, dummy_event, dummy_user, create_user):
    dummy_event.type_ = EventType.conference
    set_feature_enabled(dummy_event, 'abstracts', True)
    set_feature_enabled(dummy_event, 'abstractoutcomes', True)
    track = Track(event=dummy_event, title='Pedagogy')
    author = dummy_user
    abstract = Abstract(event=dummy_event, title='Extensive reading', friendly_id=7, submitter=author,
                        description='Original text')
    abstract.submitted_for_tracks = abstract.reviewed_for_tracks = {track}
    convener = create_user(401, first_name='Connie', last_name='Vener', email='convener@example.com')
    reviewer = create_user(402, first_name='Rita', last_name='Viewer', email='reviewer@example.com')
    stranger = create_user(403, email='stranger@example.com')
    db.session.add_all([track, abstract])
    db.session.flush()
    dummy_event.update_principal(convener, add_permissions={'track_convener'})
    track.update_principal(convener, add_permissions={'convene'})
    dummy_event.update_principal(reviewer, add_permissions={'abstract_reviewer'})
    track.update_principal(reviewer, add_permissions={'review'})
    db.session.flush()
    return abstract, author, convener, reviewer, stranger


def test_feature_seeds_minor_and_major(setup, dummy_event):
    assert [s.title for s in active_statuses(dummy_event)] == ['Minor revisions requested',
                                                               'Major revisions requested']
    seed_statuses(dummy_event)
    assert len(active_statuses(dummy_event)) == 2


def _review(abstract, user):
    abstract.reviews.append(AbstractReview(user=user, track=next(iter(abstract.reviewed_for_tracks)),
                                           proposed_action=AbstractAction.accept))


def test_roles(setup):
    abstract, author, convener, reviewer, stranger = setup
    assert user_role(abstract, convener) == MessageRole.committee
    # A reviewer joins the discussion only once they have written their
    # review, so that it cannot sway them.
    assert user_role(abstract, reviewer) is None
    _review(abstract, reviewer)
    assert user_role(abstract, reviewer) == MessageRole.reviewer
    assert user_role(abstract, author) == MessageRole.author
    assert user_role(abstract, stranger) is None


def test_assigned_reviewers_from_the_contract_count_as_reviewers(setup):
    abstract, __, __, reviewer, stranger = setup

    def _assigned(sender, **kwargs):
        return {stranger}

    contract.assigned_reviewers.connect(_assigned)
    try:
        assert user_role(abstract, stranger) is None
        _review(abstract, stranger)
        _review(abstract, reviewer)
        assert user_role(abstract, stranger) == MessageRole.reviewer
        # Reviewed, but no longer assigned (stepped aside, excluded): out.
        assert user_role(abstract, reviewer) is None
    finally:
        contract.assigned_reviewers.disconnect(_assigned)


def test_names_hide_the_committee_and_reviewers_from_authors(setup, dummy_event):
    abstract, author, convener, reviewer, __ = setup
    from_committee = post_message(abstract, convener, MessageRole.committee, 'Please shorten it.')
    from_reviewer = post_message(abstract, reviewer, MessageRole.reviewer, 'What sample size?')
    from_author = post_message(abstract, author, MessageRole.author, 'Done.')

    # The author: a role for the committee, a number for the reviewer.
    assert display_name(from_committee, author, MessageRole.author, 'double') == 'Track Convener'
    assert display_name(from_reviewer, author, MessageRole.author, 'double') == 'Reviewer 1'
    assert display_name(from_author, author, MessageRole.author, 'double') == 'You'
    # A reviewer: the author is hidden only under double-blind.
    assert display_name(from_author, reviewer, MessageRole.reviewer, 'double') == 'Author'
    assert display_name(from_author, reviewer, MessageRole.reviewer, 'single') == author.full_name
    assert display_name(from_committee, reviewer, MessageRole.reviewer, 'single') == 'Track Convener'
    # The committee sees everyone.
    assert display_name(from_reviewer, convener, MessageRole.committee, 'double') == 'Rita Viewer (Reviewer 1)'
    assert display_name(from_author, convener, MessageRole.committee, 'double') == author.full_name


def test_a_judge_shows_as_the_committee_label(setup, dummy_event, create_user):
    abstract, author, __, __, __ = setup
    manager = create_user(404, email='manager@example.com')
    dummy_event.update_principal(manager, full_access=True)
    message = post_message(abstract, manager, MessageRole.committee, 'Hello')
    assert display_name(message, author, MessageRole.author, 'none') == 'Review Committee'
    from indico_abstractoutcomes.plugin import AbstractOutcomesPlugin
    AbstractOutcomesPlugin.event_settings.set(dummy_event, 'committee_label', 'Programme Committee')
    assert display_name(message, author, MessageRole.author, 'none') == 'Programme Committee'


def test_reviewer_numbers_are_stable_and_contract_wins(setup, create_user):
    abstract, __, __, reviewer, stranger = setup
    assert reviewer_number(abstract, reviewer) == 1
    assert reviewer_number(abstract, stranger) == 2
    assert reviewer_number(abstract, reviewer) == 1

    def _number(sender, user, **kwargs):
        return 5

    contract.reviewer_number.connect(_number)
    try:
        assert reviewer_number(abstract, reviewer) == 5
    finally:
        contract.reviewer_number.disconnect(_number)


def test_committee_notes_stay_with_the_committee(setup):
    abstract, author, convener, __, __ = setup
    post_message(abstract, convener, MessageRole.committee, 'internal', committee_only=True)
    post_message(abstract, convener, MessageRole.committee, 'public')
    assert [m.body for m in visible_messages(abstract, MessageRole.author)] == ['public']
    assert [m.body for m in visible_messages(abstract, MessageRole.reviewer)] == ['public']
    assert len(visible_messages(abstract, MessageRole.committee)) == 2
    # Only the committee can write a committee-only note.
    note = post_message(abstract, author, MessageRole.author, 'sneaky', committee_only=True)
    assert not note.committee_only


@pytest.mark.usefixtures('request_context')
def test_revision_flow(setup, dummy_event):
    abstract, author, convener, __, stranger = setup
    minor = active_statuses(dummy_event)[0]
    assert not can_submit_revision(abstract, author)
    message = set_status(abstract, minor, convener, 'Tighten the method section.')
    assert message.kind == MessageKind.status_change
    assert abstract.abstractoutcomes_outcome.status == minor
    assert can_submit_revision(abstract, author)
    assert not can_submit_revision(abstract, stranger)
    revision = submit_revision(abstract, author, 'Extensive reading, revised', 'New text', 'Shortened.')
    assert revision.kind == MessageKind.revision_submitted
    assert abstract.title == 'Extensive reading, revised'
    assert str(abstract.description) == 'New text'
    assert abstract.abstractoutcomes_outcome.awaiting_committee
    # The committee acting again resets the "ready for another look" flag.
    set_status(abstract, minor, convener, 'Nearly there.')
    assert not abstract.abstractoutcomes_outcome.awaiting_committee


def test_status_without_revision_blocks_revising(setup, dummy_event, db):
    abstract, author, convener, __, __ = setup
    status = active_statuses(dummy_event)[0]
    status.allows_revision = False
    db.session.flush()
    set_status(abstract, status, convener)
    assert not can_submit_revision(abstract, author)
    with pytest.raises(OutcomeError):
        submit_revision(abstract, author, 'x', 'y')


@pytest.mark.usefixtures('request_context')
def test_core_judgment_clears_the_status(setup, dummy_event, db):
    abstract, __, convener, __, __ = setup
    set_status(abstract, active_statuses(dummy_event)[1], convener)
    db.session.flush()
    # As after a commit: judging an expired abstract must not autoflush the
    # half-judged row from inside the state listener.
    db.session.expire(abstract)
    judge_abstract(abstract, {'judgment_comment': '', 'accepted_track': next(iter(abstract.reviewed_for_tracks))},
                   AbstractAction.reject, convener)
    db.session.flush()
    db.session.expire(abstract)
    assert abstract.state == AbstractState.rejected
    assert abstract.abstractoutcomes_outcome is None
    with pytest.raises(OutcomeError):
        set_status(abstract, active_statuses(dummy_event)[0], convener)


def test_clear_status_leaves_a_committee_note(setup, dummy_event):
    abstract, __, convener, __, __ = setup
    set_status(abstract, active_statuses(dummy_event)[0], convener)
    note = clear_status(abstract, convener)
    assert note.committee_only
    assert abstract.abstractoutcomes_outcome is None
