# This file is part of the Abstract Outcomes plugin for Indico.
# Copyright (C) 2026 Adam Jenkins
#
# The Abstract Outcomes plugin is free software; you can redistribute
# it and/or modify it under the terms of the MIT License;
# see the LICENSE file for more details.

from indico.core.db import db
from indico.modules.events.abstracts.models.abstracts import Abstract
from indico.modules.events.abstracts.models.persons import AbstractPersonLink
from indico.modules.events.models.persons import EventPerson

from indico_abstractoutcomes.models.outcomes import AbstractOutcome, ThreadMessage


def can_see_list(event, user):
    """Abstract managers, and anyone convening at least one track."""
    if not user:
        return False
    if event.can_manage(user, permission='abstracts'):
        return True
    return any(track.can_convene(user) for track in event.tracks)


def owned_abstracts_query(event, user):
    """The event's abstracts that `user` submitted or is a person on."""
    linked = (db.session.query(AbstractPersonLink.abstract_id)
              .join(EventPerson, AbstractPersonLink.person_id == EventPerson.id)
              .filter(EventPerson.user_id == user.id))
    return Abstract.query.filter(Abstract.event_id == event.id, ~Abstract.is_deleted,
                                 db.or_(Abstract.submitter_id == user.id, Abstract.id.in_(linked)))


def discussed_abstracts(event, user):
    """The user's own abstracts that have a status or any author-visible message."""
    if not user:
        return []
    has_outcome = db.session.query(AbstractOutcome.abstract_id)
    has_message = db.session.query(ThreadMessage.abstract_id).filter(~ThreadMessage.committee_only)
    return (owned_abstracts_query(event, user)
            .filter(db.or_(Abstract.id.in_(has_outcome), Abstract.id.in_(has_message)))
            .order_by(Abstract.friendly_id)
            .all())


def has_discussions(event, user):
    return bool(discussed_abstracts(event, user))
