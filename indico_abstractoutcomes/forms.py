# This file is part of the Abstract Outcomes plugin for Indico.
# Copyright (C) 2026 Adam Jenkins
#
# The Abstract Outcomes plugin is free software; you can redistribute
# it and/or modify it under the terms of the MIT License;
# see the LICENSE file for more details.

from wtforms.fields import BooleanField, SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, Optional

from indico.web.forms.base import IndicoForm
from indico.web.forms.widgets import SwitchWidget

from indico_abstractoutcomes import _
from indico_abstractoutcomes.models.outcomes import STATUS_COLORS


class SettingsForm(IndicoForm):
    committee_label = StringField(_('Committee name shown to authors'), [Optional()],
                                  render_kw={'placeholder': _('Review Committee')},
                                  description=_('What authors and reviewers see instead of the name of a '
                                                'convener or organiser who writes in a discussion.'))
    reviewers_can_post = BooleanField(_('Reviewers can write in discussions'), widget=SwitchWidget(),
                                      description=_('They always appear to authors as "Reviewer 1", "Reviewer 2", '
                                                    '... Reviewers can read the author-visible discussion either '
                                                    'way.'))
    notify_committee = BooleanField(_('Email conveners about replies and revisions'), widget=SwitchWidget())


class StatusForm(IndicoForm):
    title = StringField(_('Name'), [DataRequired()])
    author_title = StringField(_('Name shown to the author'), [Optional()],
                               description=_('Leave empty to show the same name.'))
    allows_revision = BooleanField(_('Author may submit a revision'), widget=SwitchWidget(), default=True)
    color = SelectField(_('Colour'), choices=[(c, c) for c in STATUS_COLORS])


class MessageForm(IndicoForm):
    body = TextAreaField(_('Message'), [DataRequired()], render_kw={'rows': 5})
    committee_only = BooleanField(_('Committee only'), widget=SwitchWidget(),
                                  description=_('A note for the other conveners and organisers. Authors and '
                                                'reviewers never see it.'))


class SetStatusForm(IndicoForm):
    status_id = SelectField(_('Status'), [DataRequired()], coerce=int)
    body = TextAreaField(_('Message to the author'), render_kw={'rows': 5},
                         description=_('What should change? The author sees this, signed with the committee '
                                       'name.'))

    def __init__(self, *args, statuses, **kwargs):
        super().__init__(*args, **kwargs)
        self.status_id.choices = [(s.id, s.title) for s in statuses]


class RevisionForm(IndicoForm):
    title = StringField(_('Title'), [DataRequired()])
    description = TextAreaField(_('Content'), [DataRequired()], render_kw={'rows': 14},
                                description=_('Markdown formatting is supported.'))
    note = TextAreaField(_('Note to the committee'), render_kw={'rows': 4},
                         description=_('Optional: what you changed, or answers to their questions.'))
