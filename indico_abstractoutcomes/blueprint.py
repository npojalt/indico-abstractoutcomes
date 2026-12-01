# This file is part of the Abstract Outcomes plugin for Indico.
# Copyright (C) 2026 Adam Jenkins
#
# The Abstract Outcomes plugin is free software; you can redistribute
# it and/or modify it under the terms of the MIT License;
# see the LICENSE file for more details.

from indico.core.plugins import IndicoPluginBlueprint

from indico_abstractoutcomes.controllers import (RHClearStatus, RHDiscussion, RHList, RHMine, RHPost, RHResend,
                                                 RHRevise, RHSetStatus, RHSettings, RHStatusDelete, RHStatusEdit)


# Every URL below 404s unless the event has the Abstract Outcomes feature on.
blueprint = IndicoPluginBlueprint('abstractoutcomes', __name__, url_prefix='/event/<int:event_id>',
                                  event_feature='abstractoutcomes')

blueprint.add_url_rule('/manage/abstract-outcomes/', 'settings', RHSettings, methods=('GET', 'POST'))
blueprint.add_url_rule('/manage/abstract-outcomes/statuses/new', 'status_create', RHStatusEdit,
                       methods=('GET', 'POST'))
blueprint.add_url_rule('/manage/abstract-outcomes/statuses/<int:status_id>', 'status_edit', RHStatusEdit,
                       methods=('GET', 'POST'))
blueprint.add_url_rule('/manage/abstract-outcomes/statuses/<int:status_id>/delete', 'status_delete',
                       RHStatusDelete, methods=('POST',))

blueprint.add_url_rule('/abstract-outcomes/', 'list', RHList)
blueprint.add_url_rule('/abstract-outcomes/mine', 'mine', RHMine)
blueprint.add_url_rule('/abstract-outcomes/<int:abstract_id>/', 'discussion', RHDiscussion)
blueprint.add_url_rule('/abstract-outcomes/<int:abstract_id>/post', 'post', RHPost, methods=('POST',))
blueprint.add_url_rule('/abstract-outcomes/<int:abstract_id>/status', 'set_status', RHSetStatus,
                       methods=('POST',))
blueprint.add_url_rule('/abstract-outcomes/<int:abstract_id>/status/clear', 'clear_status', RHClearStatus,
                       methods=('POST',))
blueprint.add_url_rule('/abstract-outcomes/<int:abstract_id>/revise', 'revise', RHRevise, methods=('GET', 'POST'))
blueprint.add_url_rule('/abstract-outcomes/<int:abstract_id>/resend', 'resend', RHResend, methods=('POST',))
