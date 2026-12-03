# This file is part of the Abstract Outcomes plugin for Indico.
# Copyright (C) 2026 Adam Jenkins
#
# The Abstract Outcomes plugin is free software; you can redistribute
# it and/or modify it under the terms of the MIT License;
# see the LICENSE file for more details.

"""Placeholders for a status's message template.

They are filled in when a convener opens the "Set the outcome" form, so
what they edit and send is plain text -- reviewer comments included --
with nothing left to be replaced later.
"""

import re
from operator import itemgetter

from indico.core.plugins import url_for_plugin
from indico.util.placeholders import Placeholder, replace_placeholders

from indico_abstractoutcomes import _, contract


CONTEXT = 'abstractoutcomes-status-message'

#: The "[Recommendation: ...]" line Review Assignment puts first in the comment
#: it stores on core's review. A recommendation is for the committee only.
_RECOMMENDATION_LINE = re.compile(r'\A\[[^\]\n]*\][ \t]*(?:\n+|\Z)')


def render_status_message(status, abstract):
    """The status's message template filled in for `abstract`; empty when it has none."""
    if not status.message_template:
        return ''
    return replace_placeholders(CONTEXT, status.message_template, escape_html=False, abstract=abstract,
                                status=status)


def reviewer_comments(abstract):
    """The reviewers' comments, each headed "Reviewer n", in reviewer order.

    With Review Assignment active only the reviews of reviewers who still hold
    the assignment count -- an excluded review or one from a reviewer who
    stepped aside is left out -- and its recommendation line is removed.
    """
    from indico_abstractoutcomes.logic import reviewer_number

    assigned = contract.first_value(contract.assigned_reviewers, abstract)
    comments = []
    for review in abstract.reviews:
        if assigned is not None and review.user not in assigned:
            continue
        text = review.comment or ''
        if assigned is not None:
            text = _RECOMMENDATION_LINE.sub('', text, count=1)
        text = text.strip()
        if text:
            comments.append((reviewer_number(abstract, review.user), review.track.title, text))
    return '\n\n'.join(_('Reviewer {}').format(number) + f':\n{text}'
                       for number, _track, text in sorted(comments, key=itemgetter(0, 1)))


class AbstractIDPlaceholder(Placeholder):
    name = 'abstract_id'
    description = _('The number of the abstract')

    @classmethod
    def render(cls, abstract, **kwargs):
        return str(abstract.friendly_id)


class AbstractTitlePlaceholder(Placeholder):
    name = 'abstract_title'
    description = _('The title of the abstract')

    @classmethod
    def render(cls, abstract, **kwargs):
        return abstract.title


class EventTitlePlaceholder(Placeholder):
    name = 'event_title'
    description = _('The title of the event')

    @classmethod
    def render(cls, abstract, **kwargs):
        return abstract.event.title


class TrackPlaceholder(Placeholder):
    name = 'track'
    description = _('The track(s) the abstract is under review in')

    @classmethod
    def render(cls, abstract, **kwargs):
        return ', '.join(sorted(t.title for t in abstract.reviewed_for_tracks))


class StatusPlaceholder(Placeholder):
    name = 'status'
    description = _('The status, as the author sees it')

    @classmethod
    def render(cls, status, **kwargs):
        return status.author_title


class CommitteeNamePlaceholder(Placeholder):
    name = 'committee_name'
    description = _('The committee name shown to authors')

    @classmethod
    def render(cls, abstract, **kwargs):
        from indico_abstractoutcomes.logic import committee_label
        return str(committee_label(abstract.event))


class DiscussionURLPlaceholder(Placeholder):
    name = 'discussion_url'
    description = _('The link to the discussion page, where the author can reply and revise')

    @classmethod
    def render(cls, abstract, **kwargs):
        return url_for_plugin('abstractoutcomes.discussion', abstract, _external=True)


class ReviewerCommentsPlaceholder(Placeholder):
    name = 'reviewer_comments'
    description = _('The comments of the reviewers, each headed "Reviewer 1", "Reviewer 2", ... -- never their '
                    'names')

    @classmethod
    def render(cls, abstract, **kwargs):
        return reviewer_comments(abstract)


PLACEHOLDERS = (AbstractIDPlaceholder, AbstractTitlePlaceholder, EventTitlePlaceholder, TrackPlaceholder,
                StatusPlaceholder, CommitteeNamePlaceholder, DiscussionURLPlaceholder, ReviewerCommentsPlaceholder)
