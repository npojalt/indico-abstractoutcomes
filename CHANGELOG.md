# Changelog

## 0.1.1 (2026-12-02)

- Organisers with only the abstracts management permission can now open
  the settings page and edit statuses. Before, the menu entry was shown to
  them but the page refused them.

## 0.1.0 (2026-12-01)

- First version. See README.md for what it does.
- Resend from the outcomes list: to the authors, to the committee, or (with
  Review Assignment) a reminder to reviewers who still owe a review. Every
  resend is logged.
- Revisions can change the custom fields the organisers choose, and make
  earlier reviews stale when Review Assignment is installed.
- A reviewer reads an abstract's thread only after submitting their own
  review of it.
- Japanese translation. Emails are sent in each recipient's language.
- Release workflow: tagging `v<version>` publishes the wheel, with compiled
  translations, on the GitHub release.
