# This file is part of the Abstract Outcomes plugin for Indico.
# Copyright (C) 2026 Adam Jenkins
#
# The Abstract Outcomes plugin is free software; you can redistribute
# it and/or modify it under the terms of the MIT License;
# see the LICENSE file for more details.

from indico.core.db import db
from indico.core.db.sqlalchemy import PyIntEnum, UTCDateTime
from indico.util.date_time import now_utc
from indico.util.enum import RichIntEnum
from indico.util.string import format_repr

from indico_abstractoutcomes import _


#: The colours a status may be shown in -- core's tag classes.
STATUS_COLORS = ('warning', 'highlight', 'error', 'success', 'visited', 'strong')


class MessageRole(RichIntEnum):
    __titles__ = [None, _('Committee'), _('Reviewer'), _('Author')]
    committee = 1
    reviewer = 2
    author = 3


class MessageKind(RichIntEnum):
    __titles__ = [None, _('Message'), _('Status change'), _('Revision submitted')]
    message = 1
    status_change = 2
    revision_submitted = 3


class OutcomeStatus(db.Model):
    """An outcome an abstract can be given short of a final decision -- e.g. Minor revisions requested."""

    __tablename__ = 'statuses'
    __table_args__ = {'schema': 'plugin_abstractoutcomes'}

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey('events.events.id'), nullable=False, index=True)
    #: What conveners and organisers see.
    title = db.Column(db.String, nullable=False)
    #: What the author sees. Often the same as `title`.
    author_title = db.Column(db.String, nullable=False)
    #: Whether an author whose abstract has this status may submit a revision.
    allows_revision = db.Column(db.Boolean, nullable=False, default=True)
    color = db.Column(db.String, nullable=False, default='warning')
    #: The message to the author the committee starts from when setting this
    #: status, with ``{placeholders}`` (see `placeholders.py`). Empty for none.
    message_template = db.Column(db.Text, nullable=False, default='', server_default='')
    position = db.Column(db.Integer, nullable=False, default=0)
    is_deleted = db.Column(db.Boolean, nullable=False, default=False)

    event = db.relationship('Event', lazy=True)

    def __repr__(self):
        return format_repr(self, 'id', 'event_id', is_deleted=False, _text=self.title)


class AbstractOutcome(db.Model):
    """The status currently set on an abstract. Removed when core judges it."""

    __tablename__ = 'outcomes'
    __table_args__ = {'schema': 'plugin_abstractoutcomes'}

    abstract_id = db.Column(db.Integer, db.ForeignKey('event_abstracts.abstracts.id'), primary_key=True)
    status_id = db.Column(db.Integer, db.ForeignKey('plugin_abstractoutcomes.statuses.id'), nullable=False,
                          index=True)
    set_by_id = db.Column(db.Integer, db.ForeignKey('users.users.id'), nullable=True)
    set_dt = db.Column(UTCDateTime, nullable=False, default=now_utc)
    #: When the author last submitted a revision while in this status. Cleared
    #: whenever the committee sets a status again.
    revision_submitted_dt = db.Column(UTCDateTime, nullable=True)

    abstract = db.relationship('Abstract', lazy=True,
                               backref=db.backref('abstractoutcomes_outcome', uselist=False, lazy=True))
    status = db.relationship('OutcomeStatus', lazy=True)
    set_by = db.relationship('User', lazy=True)

    @property
    def awaiting_committee(self):
        return self.revision_submitted_dt is not None

    def __repr__(self):
        return format_repr(self, 'abstract_id', 'status_id')


class ThreadMessage(db.Model):
    """One entry in an abstract's discussion thread."""

    __tablename__ = 'messages'
    __table_args__ = {'schema': 'plugin_abstractoutcomes'}

    id = db.Column(db.Integer, primary_key=True)
    abstract_id = db.Column(db.Integer, db.ForeignKey('event_abstracts.abstracts.id'), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.users.id'), nullable=False, index=True)
    role = db.Column(PyIntEnum(MessageRole), nullable=False)
    kind = db.Column(PyIntEnum(MessageKind), nullable=False, default=MessageKind.message)
    body = db.Column(db.Text, nullable=False, default='')
    #: Notes among the committee, never shown to authors or reviewers.
    committee_only = db.Column(db.Boolean, nullable=False, default=False)
    #: For a status change, the status that was set (None when it was cleared).
    status_id = db.Column(db.Integer, db.ForeignKey('plugin_abstractoutcomes.statuses.id'), nullable=True)
    created_dt = db.Column(UTCDateTime, nullable=False, default=now_utc)

    abstract = db.relationship('Abstract', lazy=True)
    user = db.relationship('User', lazy=True)
    status = db.relationship('OutcomeStatus', lazy=True)

    def __repr__(self):
        return format_repr(self, 'id', 'abstract_id', 'user_id', role=None, kind=None)


class ReviewerLabel(db.Model):
    """The "Reviewer n" a reviewer is shown as in one abstract's thread, kept once handed out."""

    __tablename__ = 'reviewer_labels'
    __table_args__ = (db.UniqueConstraint('abstract_id', 'user_id'),
                      db.UniqueConstraint('abstract_id', 'number'),
                      {'schema': 'plugin_abstractoutcomes'})

    id = db.Column(db.Integer, primary_key=True)
    abstract_id = db.Column(db.Integer, db.ForeignKey('event_abstracts.abstracts.id'), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.users.id'), nullable=False)
    number = db.Column(db.Integer, nullable=False)

    def __repr__(self):
        return format_repr(self, 'abstract_id', 'user_id', 'number')


class ResendTarget(RichIntEnum):
    __titles__ = [None, _('Authors'), _('Committee'), _('Reviewers')]
    authors = 1
    committee = 2
    reviewers = 3


class ResendLog(db.Model):
    """A notification sent again by hand from the outcomes list."""

    __tablename__ = 'resends'
    __table_args__ = {'schema': 'plugin_abstractoutcomes'}

    id = db.Column(db.Integer, primary_key=True)
    abstract_id = db.Column(db.Integer, db.ForeignKey('event_abstracts.abstracts.id'), nullable=False, index=True)
    target = db.Column(PyIntEnum(ResendTarget), nullable=False)
    #: The thread message resent; None for a reminder to the reviewers.
    message_id = db.Column(db.Integer, db.ForeignKey('plugin_abstractoutcomes.messages.id'), nullable=True)
    #: How many people it went to.
    recipients = db.Column(db.Integer, nullable=False, default=0)
    sent_by_id = db.Column(db.Integer, db.ForeignKey('users.users.id'), nullable=False)
    sent_dt = db.Column(UTCDateTime, nullable=False, default=now_utc)

    abstract = db.relationship('Abstract', lazy=True)
    message = db.relationship('ThreadMessage', lazy=True)
    sent_by = db.relationship('User', lazy=True)

    def __repr__(self):
        return format_repr(self, 'id', 'abstract_id', target=None)
