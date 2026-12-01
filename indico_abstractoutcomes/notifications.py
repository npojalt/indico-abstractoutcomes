# This file is part of the Abstract Outcomes plugin for Indico.
# Copyright (C) 2026 Adam Jenkins
#
# The Abstract Outcomes plugin is free software; you can redistribute
# it and/or modify it under the terms of the MIT License;
# see the LICENSE file for more details.

from collections import defaultdict

from indico.core.notifications import make_email, send_email
from indico.util.i18n import force_locale
from indico.web.flask.templating import get_template_module

from indico_abstractoutcomes.logic import blind_mode, display_name
from indico_abstractoutcomes.models.outcomes import MessageRole
from indico_abstractoutcomes.util import committee_for


def _user_locale(user):
    return user.settings.get('lang') if user else None


def _send_per_locale(recipients, render, event, module):
    """BCC one email per recipient language, each rendered in that language.

    Core sends notifications in the recipient's language, not the language of
    whoever clicked. A recipient without a language setting (or without an
    account) gets the server default.

    :param recipients: ``{email: locale or None}``
    :param render: called with the locale forced; returns the template module
    """
    by_locale = defaultdict(set)
    for email, locale in recipients.items():
        by_locale[locale].add(email)
    for locale, emails in by_locale.items():
        with force_locale(locale):
            email = make_email(bcc_list=emails, template=render())
        send_email(email, event, module)


def author_emails(abstract):
    """The submitter and the primary authors -- the people a revision request is for.

    :return: ``{email: locale or None}``
    """
    emails = {link.person.email: _user_locale(link.person.user)
              for link in abstract.primary_authors if link.person.email}
    emails[abstract.submitter.email] = _user_locale(abstract.submitter)
    return emails


def notify_authors(message, resent=False):
    """Tell the authors about a message or status they can see, naming the sender only by role.

    :return: how many people it went to.
    """
    if message.committee_only:
        return 0
    abstract = message.abstract
    recipients = author_emails(abstract)
    recipients.pop(message.user.email, None)
    if not recipients:
        return 0
    mode = blind_mode(abstract.event)

    def render():
        # The sender label ("Track Convener", "Reviewer 2") is translated too.
        sender = display_name(message, None, MessageRole.author, mode)
        return get_template_module('abstractoutcomes:emails/to_author.txt', abstract=abstract, message=message,
                                   sender=sender, resent=resent)

    # BCC: co-authors need not learn each other's addresses from this mail.
    _send_per_locale(recipients, render, abstract.event, 'Abstract outcomes')
    return len(recipients)


def notify_committee(message, resent=False):
    """Tell the conveners (or abstract managers) that an author or reviewer wrote, or a revision arrived.

    :return: how many people it went to.
    """
    abstract = message.abstract
    recipients = {u.email: _user_locale(u) for u in committee_for(abstract)}
    recipients.pop(message.user.email, None)
    if not recipients:
        return 0

    def render():
        sender = display_name(message, None, MessageRole.committee, 'none')
        return get_template_module('abstractoutcomes:emails/to_committee.txt', abstract=abstract, message=message,
                                   sender=sender, resent=resent)

    _send_per_locale(recipients, render, abstract.event, 'Abstract outcomes')
    return len(recipients)
