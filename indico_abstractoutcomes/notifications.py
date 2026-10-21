# This file is part of the Abstract Outcomes plugin for Indico.
# Copyright (C) 2026 Adam Jenkins
#
# The Abstract Outcomes plugin is free software; you can redistribute
# it and/or modify it under the terms of the MIT License;
# see the LICENSE file for more details.

from indico.core.notifications import make_email, send_email
from indico.web.flask.templating import get_template_module

from indico_abstractoutcomes.logic import blind_mode, display_name
from indico_abstractoutcomes.models.outcomes import MessageRole
from indico_abstractoutcomes.util import committee_for


def author_emails(abstract):
    """The submitter and the primary authors -- the people a revision request is for."""
    emails = {abstract.submitter.email}
    emails |= {link.person.email for link in abstract.primary_authors if link.person.email}
    return emails


def notify_authors(message):
    """Tell the authors about a message or status they can see, naming the sender only by role."""
    if message.committee_only:
        return
    abstract = message.abstract
    recipients = author_emails(abstract) - {message.user.email}
    if not recipients:
        return
    sender = display_name(message, None, MessageRole.author, blind_mode(abstract.event))
    tpl = get_template_module('abstractoutcomes:emails/to_author.txt', abstract=abstract, message=message,
                              sender=sender)
    # BCC: co-authors need not learn each other's addresses from this mail.
    send_email(make_email(bcc_list=recipients, template=tpl), abstract.event, 'Abstract outcomes')


def notify_committee(message):
    """Tell the conveners (or abstract managers) that an author or reviewer wrote, or a revision arrived."""
    abstract = message.abstract
    recipients = {u.email for u in committee_for(abstract)} - {message.user.email}
    if not recipients:
        return
    sender = display_name(message, None, MessageRole.committee, 'none')
    tpl = get_template_module('abstractoutcomes:emails/to_committee.txt', abstract=abstract, message=message,
                              sender=sender)
    send_email(make_email(bcc_list=recipients, template=tpl), abstract.event, 'Abstract outcomes')
