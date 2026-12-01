# This file is part of the Abstract Outcomes plugin for Indico.
# Copyright (C) 2026 Adam Jenkins
#
# The Abstract Outcomes plugin is free software; you can redistribute
# it and/or modify it under the terms of the MIT License;
# see the LICENSE file for more details.

"""Who may see and say what in a thread, and how each person is named to each other person."""

from indico.core.db import db
from indico.modules.events.abstracts.models.abstracts import AbstractState
from indico.modules.events.abstracts.operations import update_abstract
from indico.modules.logs.models.entries import EventLogRealm, LogKind
from indico.util.date_time import now_utc

from indico_abstractoutcomes import _, contract
from indico_abstractoutcomes.models.outcomes import (AbstractOutcome, MessageKind, MessageRole, OutcomeStatus,
                                                     ResendLog, ResendTarget, ReviewerLabel, ThreadMessage)


#: Statuses a newly enabled event starts with, as (title, allows revision, colour).
DEFAULT_STATUSES = (
    (_('Minor revisions requested'), True, 'warning'),
    (_('Major revisions requested'), True, 'error'),
)


class OutcomeError(ValueError):
    """Something the rules do not allow."""


def _settings():
    from indico_abstractoutcomes.plugin import AbstractOutcomesPlugin
    return AbstractOutcomesPlugin.event_settings


def is_reviewer(abstract, user):
    """Someone who has reviewed the abstract, and so may join its discussion.

    Writing the review comes first: a reviewer who could read the thread
    beforehand -- other reviewers' views, the committee's -- would no longer
    review independently. When Review Assignment is active the reviewer must
    also still hold the assignment (not have stepped aside or been excluded).
    """
    if not any(review.user == user for review in abstract.reviews):
        return False
    assigned = contract.first_value(contract.assigned_reviewers, abstract)
    return assigned is None or user in assigned


def user_role(abstract, user):
    """The role `user` takes in the abstract's thread, or None if they have no place in it.

    Committee wins over the others: someone who convenes the track and also
    reviews in it speaks for the committee.
    """
    if not user:
        return None
    if abstract.can_judge(user) or abstract.can_convene(user):
        return MessageRole.committee
    if is_reviewer(abstract, user):
        return MessageRole.reviewer
    if abstract.user_owns(user):
        return MessageRole.author
    return None


def can_post(abstract, role):
    if role == MessageRole.reviewer:
        return _settings().get(abstract.event, 'reviewers_can_post')
    return role is not None


def visible_messages(abstract, role):
    """The thread as someone in `role` may read it, oldest first."""
    query = ThreadMessage.query.filter_by(abstract_id=abstract.id)
    if role != MessageRole.committee:
        query = query.filter(~ThreadMessage.committee_only)
    return query.order_by(ThreadMessage.created_dt, ThreadMessage.id).all()


def reviewer_number(abstract, user):
    """The stable "Reviewer n" for a reviewer on this abstract.

    Review Assignment's numbering wins when it is active, so a reviewer is the
    same number on the review page and in the thread. Otherwise numbers are
    handed out here in order of first appearance and kept.
    """
    number = contract.first_value(contract.reviewer_number, abstract, user=user)
    if number is not None:
        return number
    label = ReviewerLabel.query.filter_by(abstract_id=abstract.id, user_id=user.id).first()
    if label is None:
        taken = db.session.query(db.func.max(ReviewerLabel.number)).filter_by(abstract_id=abstract.id).scalar()
        label = ReviewerLabel(abstract_id=abstract.id, user_id=user.id, number=(taken or 0) + 1)
        db.session.add(label)
        db.session.flush()
    return label.number


def committee_label(event):
    return _settings().get(event, 'committee_label') or _('Review Committee')


def display_name(message, viewer, viewer_role, blind_mode):
    """How the poster of `message` is named to `viewer`.

    The committee sees everyone's real name. Nobody else ever sees a
    committee member's or a reviewer's name: they read the committee label
    ("Track Convener" for someone whose only right is convening) or "Reviewer
    n". Authors are named, except to reviewers when the review is double-blind.
    """
    abstract = message.abstract
    poster = message.user
    if poster == viewer:
        return _('You')
    if message.role == MessageRole.committee:
        if viewer_role == MessageRole.committee:
            return poster.full_name
        if not abstract.can_judge(poster) and abstract.can_convene(poster):
            return _('Track Convener')
        return committee_label(abstract.event)
    if message.role == MessageRole.reviewer:
        label = _('Reviewer {}').format(reviewer_number(abstract, poster))
        if viewer_role == MessageRole.committee:
            return f'{poster.full_name} ({label})'
        return label
    if viewer_role == MessageRole.reviewer and blind_mode == 'double':
        return _('Author')
    return poster.full_name


def blind_mode(event):
    return contract.first_value(contract.blind_mode, event, default='none')


def active_statuses(event):
    return (OutcomeStatus.query
            .filter_by(event_id=event.id, is_deleted=False)
            .order_by(OutcomeStatus.position, OutcomeStatus.id)
            .all())


def seed_statuses(event):
    if OutcomeStatus.query.filter_by(event_id=event.id).has_rows():
        return
    for position, (title, allows_revision, color) in enumerate(DEFAULT_STATUSES, 1):
        db.session.add(OutcomeStatus(event_id=event.id, title=str(title), author_title=str(title),
                                     allows_revision=allows_revision, color=color, position=position))
    db.session.flush()


def post_message(abstract, user, role, body, committee_only=False, kind=MessageKind.message, status=None):
    if role != MessageRole.committee:
        committee_only = False
    message = ThreadMessage(abstract=abstract, user=user, role=role, kind=kind, body=body or '',
                            committee_only=committee_only, status=status)
    db.session.add(message)
    db.session.flush()
    return message


def set_status(abstract, status, user, body=''):
    """Give an abstract an outcome status, telling the author in the thread."""
    if abstract.state != AbstractState.submitted:
        raise OutcomeError(_('Only an abstract still awaiting a decision can be given a status.'))
    if status.event_id != abstract.event_id or status.is_deleted:
        raise OutcomeError(_('That status does not belong to this event.'))
    outcome = abstract.abstractoutcomes_outcome
    if outcome is None:
        outcome = AbstractOutcome(abstract=abstract)
        db.session.add(outcome)
    outcome.status = status
    outcome.set_by = user
    outcome.set_dt = now_utc()
    outcome.revision_submitted_dt = None
    message = post_message(abstract, user, MessageRole.committee, body, kind=MessageKind.status_change,
                           status=status)
    abstract.log(EventLogRealm.reviewing, LogKind.change, 'Abstract outcomes',
                 f'Status of {abstract.verbose_title} set to "{status.title}"', user)
    return message


def clear_status(abstract, user):
    outcome = abstract.abstractoutcomes_outcome
    if outcome is None:
        return None
    db.session.delete(outcome)
    db.session.flush()
    db.session.expire(abstract, ['abstractoutcomes_outcome'])
    abstract.log(EventLogRealm.reviewing, LogKind.change, 'Abstract outcomes',
                 f'Status of {abstract.verbose_title} cleared', user)
    return post_message(abstract, user, MessageRole.committee, '', committee_only=True,
                        kind=MessageKind.status_change)


def can_submit_revision(abstract, user):
    outcome = abstract.abstractoutcomes_outcome
    return (outcome is not None and outcome.status.allows_revision and abstract.state == AbstractState.submitted
            and abstract.user_owns(user))


def revisable_fields(event):
    """The custom abstract fields the organisers let authors change in a revision, in form order."""
    allowed = set(_settings().get(event, 'revisable_fields'))
    return [f for f in event.contribution_fields if f.is_active and f.id in allowed and f.field is not None]


def submit_revision(abstract, user, title, description, note='', custom_fields_data=None):
    """Apply an author's revision through core, so core's log records what changed.

    Unlike core's own editing, this works after the CfA modification
    deadline: the committee asked for it. Reviews written before it go
    stale, which Review Assignment hears about through the contract.

    :param custom_fields_data: ``{'custom_<id>': value}`` for revisable fields only.
    """
    if not can_submit_revision(abstract, user):
        raise OutcomeError(_('This abstract is not open for a revision.'))
    allowed = {f'custom_{f.id}' for f in revisable_fields(abstract.event)}
    custom = {k: v for k, v in (custom_fields_data or {}).items() if k in allowed}
    update_abstract(abstract, {'title': title, 'description': description}, custom)
    abstract.abstractoutcomes_outcome.revision_submitted_dt = now_utc()
    message = post_message(abstract, user, MessageRole.author, note, kind=MessageKind.revision_submitted)
    contract.revision_submitted.send(abstract, user=user)
    return message


def clear_on_final_state(abstract, new_state):
    """Core has decided the abstract: an interim status no longer means anything.

    Called from an attribute listener on `Abstract.state`, before the new
    value is in place -- hence `new_state`, and no flush here.
    """
    if new_state == AbstractState.submitted or abstract.id is None:
        return
    with db.session.no_autoflush:
        outcome = abstract.abstractoutcomes_outcome
    if outcome is not None:
        db.session.delete(outcome)


def resend_options(abstract):
    """What the committee can send again for an abstract: ``{target: thread message or None}``.

    The authors get the latest thing written to them; the committee the
    latest thing written by an author or reviewer; the reviewers -- only with
    Review Assignment, and only while someone still owes a review -- a
    reminder.
    """
    options = {}
    to_authors = (ThreadMessage.query
                  .filter(ThreadMessage.abstract_id == abstract.id, ~ThreadMessage.committee_only,
                          ThreadMessage.role != MessageRole.author)
                  .order_by(ThreadMessage.created_dt.desc(), ThreadMessage.id.desc())
                  .first())
    if to_authors is not None:
        options[ResendTarget.authors] = to_authors
    to_committee = (ThreadMessage.query
                    .filter(ThreadMessage.abstract_id == abstract.id, ThreadMessage.role != MessageRole.committee)
                    .order_by(ThreadMessage.created_dt.desc(), ThreadMessage.id.desc())
                    .first())
    if to_committee is not None:
        options[ResendTarget.committee] = to_committee
    status = contract.first_value(contract.review_status, abstract)
    if status and status['outstanding']:
        options[ResendTarget.reviewers] = None
    return options


def last_resends(abstract):
    """{target: the latest ResendLog} for an abstract."""
    result = {}
    for entry in (ResendLog.query.filter_by(abstract_id=abstract.id)
                  .order_by(ResendLog.sent_dt.desc(), ResendLog.id.desc())):
        result.setdefault(entry.target, entry)
    return result


def resend(abstract, target, user):
    """Send a notification again. Returns how many people it went to (0 if there was nothing to send)."""
    from indico_abstractoutcomes.notifications import notify_authors, notify_committee
    options = resend_options(abstract)
    if target not in options:
        return 0
    message = options[target]
    if target == ResendTarget.authors:
        count = notify_authors(message, resent=True)
    elif target == ResendTarget.committee:
        count = notify_committee(message, resent=True)
    else:
        count = contract.first_value(contract.remind_reviewers, abstract, default=0, user=user)
    db.session.add(ResendLog(abstract=abstract, target=target, message=message, recipients=count, sent_by=user))
    db.session.flush()
    abstract.log(EventLogRealm.reviewing, LogKind.other, 'Abstract outcomes',
                 f'Notification resent to {target.name} for {abstract.verbose_title}', user,
                 data={'Recipients': count})
    return count
