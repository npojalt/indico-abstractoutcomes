# This file is part of the Abstract Outcomes plugin for Indico.
# Copyright (C) 2026 Adam Jenkins
#
# The Abstract Outcomes plugin is free software; you can redistribute
# it and/or modify it under the terms of the MIT License;
# see the LICENSE file for more details.

from flask import flash, redirect, request, session
from werkzeug.exceptions import Forbidden

from indico.core.db import db
from indico.core.plugins import url_for_plugin
from indico.modules.events.abstracts.models.abstracts import Abstract, AbstractState
from indico.modules.events.controllers.base import RHDisplayEventBase
from indico.modules.events.management.controllers.base import RHManageEventBase
from indico.web.forms.base import FormDefaults

from indico_abstractoutcomes import _, contract
from indico_abstractoutcomes.access import can_see_list, discussed_abstracts
from indico_abstractoutcomes.forms import MessageForm, SetStatusForm, StatusForm, make_revision_form, make_settings_form
from indico_abstractoutcomes.logic import (OutcomeError, active_statuses, blind_mode, can_post, can_submit_revision,
                                           clear_status, display_name, last_resends, post_message, resend,
                                           resend_options, revisable_fields, set_status, submit_revision, user_role,
                                           visible_messages)
from indico_abstractoutcomes.models.outcomes import MessageKind, MessageRole, OutcomeStatus, ResendTarget, ThreadMessage
from indico_abstractoutcomes.notifications import notify_authors, notify_committee
from indico_abstractoutcomes.placeholders import render_status_message
from indico_abstractoutcomes.views import WPOutcomesDisplay, WPOutcomesMine, WPOutcomesSettings


def _settings():
    from indico_abstractoutcomes.plugin import AbstractOutcomesPlugin
    return AbstractOutcomesPlugin.event_settings


class RHOutcomesBase(RHDisplayEventBase):
    #: Read by core when building links to its abstract pages from ours.
    management = False

    def _check_access(self):
        RHDisplayEventBase._check_access(self)
        if not session.user:
            raise Forbidden


class RHList(RHOutcomesBase):
    """Every abstract awaiting a decision that the user convenes or judges, with its status and thread activity."""

    def _check_access(self):
        RHOutcomesBase._check_access(self)
        if not can_see_list(self.event, session.user):
            raise Forbidden

    def _process(self):
        track_id = request.args.get('track', type=int)
        status_id = request.args.get('status', type=int)
        abstracts = (Abstract.query
                     .filter(Abstract.event_id == self.event.id, ~Abstract.is_deleted,
                             Abstract.state == AbstractState.submitted)
                     .order_by(Abstract.friendly_id)
                     .all())
        rows = []
        for abstract in abstracts:
            if user_role(abstract, session.user) != MessageRole.committee:
                continue
            if track_id and not any(t.id == track_id for t in abstract.reviewed_for_tracks):
                continue
            outcome = abstract.abstractoutcomes_outcome
            if status_id == -1 and outcome is not None:
                continue
            if status_id and status_id != -1 and (outcome is None or outcome.status_id != status_id):
                continue
            last = (ThreadMessage.query.filter_by(abstract_id=abstract.id)
                    .order_by(ThreadMessage.created_dt.desc()).first())
            rows.append((abstract, outcome, last, resend_options(abstract), last_resends(abstract)))
        return WPOutcomesDisplay.render_template('list.html', self.event, rows=rows,
                                                 statuses=active_statuses(self.event), track_id=track_id,
                                                 status_id=status_id, ResendTarget=ResendTarget)


class RHAbstractBase(RHOutcomesBase):
    normalize_url_spec = {'locators': {lambda self: self.abstract}}

    def _process_args(self):
        RHOutcomesBase._process_args(self)
        self.abstract = (Abstract.query
                         .filter_by(id=request.view_args['abstract_id'], event_id=self.event.id, is_deleted=False)
                         .first_or_404())

    def _check_access(self):
        RHOutcomesBase._check_access(self)
        self.role = user_role(self.abstract, session.user)
        if self.role is None:
            raise Forbidden

    def _back(self):
        return redirect(url_for_plugin('abstractoutcomes.discussion', self.abstract))


class RHDiscussion(RHAbstractBase):
    def _process(self):
        mode = blind_mode(self.event)
        messages = [(m, display_name(m, session.user, self.role, mode))
                    for m in visible_messages(self.abstract, self.role)]
        statuses = active_statuses(self.event)
        status_form = None
        status_messages = {}
        if self.role == MessageRole.committee and statuses and self.abstract.state == AbstractState.submitted:
            outcome = self.abstract.abstractoutcomes_outcome
            status_form = SetStatusForm(statuses=statuses, formdata=None,
                                        obj=FormDefaults(status_id=outcome.status_id if outcome else None))
            status_messages = {s.id: render_status_message(s, self.abstract) for s in statuses}
        message_form = MessageForm(formdata=None) if can_post(self.abstract, self.role) else None
        if message_form and self.role != MessageRole.committee:
            del message_form.committee_only
        return WPOutcomesDisplay.render_template(
            'discussion.html', self.event, abstract=self.abstract, role=self.role, messages=messages,
            outcome=self.abstract.abstractoutcomes_outcome, status_form=status_form, message_form=message_form,
            status_messages=status_messages,
            can_revise=can_submit_revision(self.abstract, session.user), MessageRole=MessageRole,
            MessageKind=MessageKind, waitlist=contract.first_value(contract.waitlist_rank, self.abstract))


class RHPost(RHAbstractBase):
    def _process_POST(self):
        if not can_post(self.abstract, self.role):
            raise Forbidden
        form = MessageForm()
        if self.role != MessageRole.committee:
            del form.committee_only
        if not form.validate_on_submit():
            flash(_('Write a message first.'), 'error')
            return self._back()
        committee_only = self.role == MessageRole.committee and form.committee_only.data
        message = post_message(self.abstract, session.user, self.role, form.body.data, committee_only=committee_only)
        if self.role != MessageRole.author and not committee_only:
            notify_authors(message)
        if self.role != MessageRole.committee and _settings().get(self.event, 'notify_committee'):
            notify_committee(message)
        flash(_('Message posted.'), 'success')
        return self._back()


class RHSetStatus(RHAbstractBase):
    def _process_POST(self):
        if self.role != MessageRole.committee:
            raise Forbidden
        statuses = active_statuses(self.event)
        form = SetStatusForm(statuses=statuses)
        if form.validate_on_submit():
            status = next(s for s in statuses if s.id == form.status_id.data)
            try:
                message = set_status(self.abstract, status, session.user, form.body.data)
            except OutcomeError as exc:
                flash(str(exc), 'error')
            else:
                notify_authors(message)
                flash(_('Status set to "{}". The authors have been told.').format(status.title), 'success')
        return self._back()


class RHResend(RHAbstractBase):
    """Send a notification again -- for messages that went astray."""

    def _process_POST(self):
        if self.role != MessageRole.committee:
            raise Forbidden
        try:
            target = ResendTarget[request.form.get('target', '')]
        except KeyError:
            target = None
        count = resend(self.abstract, target, session.user) if target else 0
        if count:
            flash(_('Sent again to {target} ({count} recipient(s)).').format(target=target.title.lower(),
                                                                              count=count), 'success')
        else:
            flash(_('There was nothing to send.'), 'warning')
        return redirect(request.form.get('next') or url_for_plugin('abstractoutcomes.list', self.event))


class RHClearStatus(RHAbstractBase):
    def _process_POST(self):
        if self.role != MessageRole.committee:
            raise Forbidden
        if clear_status(self.abstract, session.user):
            flash(_('Status cleared.'), 'success')
        return self._back()


class RHRevise(RHAbstractBase):
    def _check_access(self):
        RHAbstractBase._check_access(self)
        if not can_submit_revision(self.abstract, session.user):
            raise Forbidden(_('This abstract is not open for a revision.'))

    def _process(self):
        fields = revisable_fields(self.event)
        form_cls = make_revision_form(fields)
        defaults = {f'custom_{fv.contribution_field_id}': fv.data for fv in self.abstract.field_values}
        form = form_cls(obj=FormDefaults(title=self.abstract.title, description=str(self.abstract.description),
                                         **defaults))
        if form.validate_on_submit():
            message = submit_revision(self.abstract, session.user, form.title.data, form.description.data,
                                      form.note.data, custom_fields_data=form.custom_fields_data)
            if _settings().get(self.event, 'notify_committee'):
                notify_committee(message)
            flash(_('Your revision has been submitted. The committee has been told it is ready for another look.'),
                  'success')
            return self._back()
        return WPOutcomesDisplay.render_template('revise.html', self.event, abstract=self.abstract, form=form)


class RHMine(RHOutcomesBase):
    def _process(self):
        return WPOutcomesMine.render_template('mine.html', self.event,
                                              abstracts=discussed_abstracts(self.event, session.user))


# --- organisers ------------------------------------------------------------------------------------------------


class RHSettings(RHManageEventBase):
    # The menu entry is offered to abstract managers too, not only full managers.
    PERMISSION = 'abstracts'

    def _process(self):
        settings = _settings()
        form = make_settings_form(self.event)(obj=FormDefaults(**settings.get_all(self.event)))
        if form.validate_on_submit():
            settings.set_multi(self.event, form.data)
            flash(_('Settings saved.'), 'success')
            return redirect(url_for_plugin('abstractoutcomes.settings', self.event))
        return WPOutcomesSettings.render_template('settings.html', self.event, form=form,
                                                  statuses=active_statuses(self.event))


class RHStatusEdit(RHManageEventBase):
    # The menu entry is offered to abstract managers too, not only full managers.
    PERMISSION = 'abstracts'

    normalize_url_spec = {'locators': {lambda self: self.event}, 'preserved_args': {'status_id'}}

    def _process_args(self):
        RHManageEventBase._process_args(self)
        status_id = request.view_args.get('status_id')
        self.status = (OutcomeStatus.query.filter_by(id=status_id, event_id=self.event.id, is_deleted=False)
                       .first_or_404() if status_id else None)

    def _process(self):
        form = StatusForm(obj=self.status)
        if form.validate_on_submit():
            status = self.status
            if status is None:
                position = max((s.position for s in active_statuses(self.event)), default=0) + 1
                status = OutcomeStatus(event_id=self.event.id, position=position)
                db.session.add(status)
            form.populate_obj(status)
            status.author_title = status.author_title or status.title
            status.message_template = (status.message_template or '').replace('\r\n', '\n').strip()
            db.session.flush()
            flash(_('Status saved.'), 'success')
            return redirect(url_for_plugin('abstractoutcomes.settings', self.event))
        return WPOutcomesSettings.render_template('edit_status.html', self.event, form=form, status=self.status)


class RHStatusDelete(RHStatusEdit):
    """Retire a status. Abstracts that have it keep it until the committee sets another or decides."""

    def _process_POST(self):
        self.status.is_deleted = True
        db.session.flush()
        flash(_('Status "{}" removed.').format(self.status.title), 'success')
        return redirect(url_for_plugin('abstractoutcomes.settings', self.event))
