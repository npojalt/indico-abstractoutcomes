# This file is part of the Abstract Outcomes plugin for Indico.
# Copyright (C) 2026 Adam Jenkins
#
# The Abstract Outcomes plugin is free software; you can redistribute
# it and/or modify it under the terms of the MIT License;
# see the LICENSE file for more details.

from markupsafe import Markup
from wtforms.fields import BooleanField, SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, Optional

from indico.util.placeholders import render_placeholder_info
from indico.web.forms.base import IndicoForm
from indico.web.forms.fields import IndicoSelectMultipleCheckboxField
from indico.web.forms.widgets import SwitchWidget

from indico_abstractoutcomes import _
from indico_abstractoutcomes.models.outcomes import STATUS_COLORS
from indico_abstractoutcomes.placeholders import CONTEXT


class SettingsForm(IndicoForm):
    committee_label = StringField(_('Committee name shown to authors'), [Optional()],
                                  render_kw={'placeholder': _('Review Committee')},
                                  description=_('What authors and reviewers see instead of the name of a '
                                                'convener or organiser who writes in a discussion.'))
    reviewers_can_post = BooleanField(_('Reviewers can write in discussions'), widget=SwitchWidget(),
                                      description=_('They always appear to authors as "Reviewer 1", "Reviewer 2", '
                                                    '... Either way a reviewer can read the author-visible '
                                                    'discussion only once they have submitted their review.'))
    notify_committee = BooleanField(_('Email conveners about replies and revisions'), widget=SwitchWidget())
    revisable_fields = IndicoSelectMultipleCheckboxField(_('Custom fields authors may revise'), coerce=int,
                                                         description=_('A revision always covers the title and '
                                                                       'content. Tick the custom abstract fields '
                                                                       'authors may change too.'))


def make_settings_form(event):
    choices = [(f.id, f.title) for f in event.contribution_fields if f.is_active]

    class _SettingsForm(SettingsForm):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.revisable_fields.choices = choices
            if not choices:
                del self.revisable_fields

    return _SettingsForm


class StatusForm(IndicoForm):
    title = StringField(_('Name'), [DataRequired()])
    author_title = StringField(_('Name shown to the author'), [Optional()],
                               description=_('Leave empty to show the same name.'))
    allows_revision = BooleanField(_('Author may submit a revision'), widget=SwitchWidget(), default=True)
    color = SelectField(_('Colour'), choices=[(c, c) for c in STATUS_COLORS])
    message_template = TextAreaField(_('Message template'), render_kw={'rows': 12})

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        info = render_placeholder_info(CONTEXT)
        self.message_template.description = Markup('<p>{}</p>{}').format(
            _('What the message to the author starts as when a convener picks this status. They see it with '
              'everything filled in and can change it before sending. Leave empty to start from a blank box.'),
            info)


class MessageForm(IndicoForm):
    body = TextAreaField(_('Message'), [DataRequired()], render_kw={'rows': 5})
    committee_only = BooleanField(_('Committee only'), widget=SwitchWidget(),
                                  description=_('A note for the other conveners and organisers. Authors and '
                                                'reviewers never see it.'))


class SetStatusForm(IndicoForm):
    status_id = SelectField(_('Status'), [DataRequired()], coerce=int)
    body = TextAreaField(_('Message to the author'),
                         render_kw={'rows': 14, 'style': 'width: 100%; box-sizing: border-box;'},
                         description=_('What should change? The author sees this, signed with the committee '
                                       'name. A status with a message template fills this box in when you '
                                       'pick it.'))

    def __init__(self, *args, statuses, **kwargs):
        super().__init__(*args, **kwargs)
        self.status_id.choices = [(s.id, s.title) for s in statuses]


class RevisionForm(IndicoForm):
    title = StringField(_('Title'), [DataRequired()])
    description = TextAreaField(_('Content'), [DataRequired()], render_kw={'rows': 14},
                                description=_('Markdown formatting is supported.'))

    @property
    def custom_fields_data(self):
        return {k: v for k, v in self.data.items() if k.startswith('custom_')}


def make_revision_form(fields):
    """The revision form: title, content, the revisable custom fields, then the note.

    WTForms renders fields in the order they were created, hence building
    the class here.
    """
    attrs = {f'custom_{field.id}': field.field.create_wtf_field() for field in fields}
    attrs['note'] = TextAreaField(_('Note to the committee'), render_kw={'rows': 4},
                                  description=_('Optional: what you changed, or answers to their questions.'))
    return type('RevisionFormWithFields', (RevisionForm,), attrs)
