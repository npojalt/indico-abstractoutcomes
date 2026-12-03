# Abstract Outcomes plugin for Indico

Outcomes for abstracts short of a decision, and a discussion thread with
their authors in which nobody but the committee learns who the reviewers are.

- **Statuses.** Conveners can give an abstract *Minor revisions requested*,
  *Major revisions requested*, or any status the organisers define. Each
  status has its own wording for the author, and a setting for whether the
  author may submit a revision while it is set, and can have a **message
  template**. When a convener picks the status, the message to the author
  -- now a large box -- is filled in from it, ready to edit before sending.
  Templates take placeholders like Indico's own abstract emails:
  `{abstract_title}`, `{track}`, `{status}`, `{committee_name}`,
  `{discussion_url}` and `{reviewer_comments}`, which inserts each
  reviewer's comment headed "Reviewer 1", "Reviewer 2", ... and never a
  name. With Review Assignment, only the reviews that still count are
  quoted, without their recommendation line.
- **Discussion thread on each abstract.** Conveners and organisers, the
  authors and, if the organisers allow it, the reviewers can write. A
  reviewer can read the thread only once they have submitted their own
  review of the abstract, so that it cannot sway them. A message can be
  marked committee-only, which authors and reviewers never see.
- **Anonymous to authors.**
  - Committee messages are signed with the committee's name ("Review
    Committee" unless the event sets another), or "Track Convener".
  - Reviewers appear as "Reviewer 1", "Reviewer 2", ...
  - Emails to authors carry no names either.
  - In a double-blind event (with Review Assignment installed), reviewers
    see the author only as "Author".
- **Revisions after the deadline.** When a status allows it, the author gets
  a "Submit revision" form for the title, the content and any custom fields
  the organisers chose. It works even after the Call for Abstracts' editing
  deadline, and Indico's own log records what changed. The committee is
  emailed that the abstract is ready for another look, and the outcomes
  list flags it. With Review Assignment, the reviews written before go
  stale and their reviewers are asked to look again.
- **Outcomes list.** Every undecided abstract the user convenes, with its
  status and latest activity, filterable by track and status.
- **Resend.** Each row of the outcomes list can send a notification again:
  to the authors (the latest message or status), to the committee (the
  latest reply or revision), or, with Review Assignment, a reminder to every
  reviewer who still owes a review. Each shows when it was last resent, and
  every resend is logged.
- **Decisions.** Final decisions stay in Indico's own judgment step. A
  status is cleared automatically when an abstract is accepted, rejected
  or otherwise decided.

Works alone, with Indico's own track reviewers (who join a thread once they
have reviewed). With the Review Assignment
plugin installed, assigned reviewers take part too, keeping the same
"Reviewer n" number they have on their review page.

## Who can use it

- **The outcomes list and discussions**: event managers and anyone given the
  *Abstracts* permission (under *Protection*), for every track; and track
  conveners, for the tracks they convene. Conveners are set in the
  Call for Abstracts management page, under Reviewing, with the *Roles*
  button -- per track, or for all tracks.
- **The settings and statuses**: event managers and anyone with the
  *Abstracts* permission. That permission covers the Call for Abstracts
  only, so a review convener can be given it without the rest of the event.
- Either can be given to a person, or to an event role so that everyone in
  it gets it. The settings page lists the same.

## Use

1. Install the wheel from the latest
   [release](../../releases) into the site's virtualenv (the release notes
   give the exact command), enable `abstractoutcomes` in `PLUGINS`, run
   `indico db --plugin abstractoutcomes upgrade`, and restart Indico.
2. In a conference, switch on **Abstract outcomes & discussion** under
   *Features*.
3. Edit statuses and discussion settings under *Workflows > Abstract
   outcomes*. Event managers and anyone with the abstracts management
   permission can edit them. Conveners use the "Abstract outcomes" menu
   entry. Authors get "My abstract discussions" and links in their emails.

## Languages

English and Japanese. Each email goes out in its recipient's language (their
Indico setting, else the server default), not the language of whoever
triggered it.

## Development

    pytest tests   # with INDICO_TEST_DATABASE_URI set

After changing user-facing strings, from an Indico checkout:

    indico i18n extract plugin --python <repo>
    indico i18n update plugin --python <repo>

then translate the new entries in
`indico_abstractoutcomes/translations/ja_JP/LC_MESSAGES/messages.po`. Releases compile
the catalogues into the wheel (`.github/workflows/release.yml`); tag
`v<version>` to publish one.

## Licence

MIT -- see `LICENSE`.
