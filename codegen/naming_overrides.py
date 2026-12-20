"""Stable CLI names for ambiguous or renamed Postman requests.

Like BASE_URL_OVERRIDES, these exceptions use HTTP routes, not collection order.
Current flow APIs use the unprefixed service routes verified in Cloverhound.
Legacy FDL import/export keep their original /flow-store/ routes.
Never keep a numbered collision name (`get-2`) as an alias; give the route a name.
"""

# collection -> (source group, method, path) -> (group, command, aliases)
NAMING_OVERRIDES = {
    'Webex Admin': {
        ('calling-metrics', 'GET', '/v1/analytics/callQualityStats'):
            ('metrics', 'get-call-quality-stats', ()),
        ('partner-reports-templates', 'GET', '/partner/reports/templates'):
            ('partner-reports-templates', 'list-templates', ()),
    },
    'Webex Cloud Calling': {
        ('call-controls', 'POST', '/telephony/calls/members/me/dial'):
            ('call-controls-for-me', 'dial', ()),
        ('call-controls', 'POST', '/telephony/calls/members/me/answer'):
            ('call-controls-for-me', 'answer', ()),
        ('call-controls', 'POST', '/telephony/calls/members/me/hangup'):
            ('call-controls-for-me', 'hangup', ()),
        ('call-controls', 'GET', '/telephony/calls/members/me/calls'):
            ('call-controls-for-me', 'list', ()),
        ('call-controls', 'GET', '/telephony/calls/members/me/calls/{callId}'):
            ('call-controls-for-me', 'get', ()),
        # Routes only the OpenAPI specs have.
        ('call-controls-for-me', 'POST', '/telephony/calls/members/me/retrieve'):
            ('call-controls-for-me', 'retrieve', ()),
        ('call-controls', 'POST', '/telephony/calls/members/{memberId}/retrieve'):
            ('call-controls', 'retrieve-member-id', ()),
        ('data-policies', 'GET', '/telephony/config/locations/{locationId}/dataPolicies'):
            ('data-policies', 'get-location', ()),
        ('data-policies', 'PUT', '/telephony/config/locations/{locationId}/dataPolicies'):
            ('data-policies', 'update-location', ()),
        ('data-policies', 'GET', '/telephony/config/dataPolicies/regions'):
            ('data-policies', 'list-regions', ()),
        ('user-call', 'GET', '/telephony/config/people/{personId}/executive'):
            ('user-call', 'get-executive-settings-person', ()),
        ('user-call', 'PUT', '/telephony/config/people/{personId}/executive'):
            ('user-call', 'update-executive-settings-person', ()),
        # Routes whose collection name is another route's in the same group.
        ('partner-reports-templates', 'GET', '/partner/reports/templates'):
            ('partner-reports-templates', 'list-templates', ()),
        ('call-controls', 'GET', '/telephony/calls/{callId}'):
            ('call-controls', 'get-details', ()),
        ('call-park', 'GET', '/telephony/config/locations/{locationId}/callParks/settings'):
            ('call-park', 'get-settings', ()),
        ('call-park', 'PUT', '/telephony/config/locations/{locationId}/callParks/settings'):
            ('call-park', 'update-settings', ()),
        ('announcement-repository', 'POST', '/telephony/config/locations/{locationId}/announcements'):
            ('announcement-repository', 'upload-binary-greeting-location', ()),
        ('announcement-repository', 'GET', '/telephony/config/locations/{locationId}/announcements/{announcementId}'):
            ('announcement-repository', 'get-binary-greeting-location', ()),
        ('announcement-repository', 'PUT', '/telephony/config/locations/{locationId}/announcements/{announcementId}'):
            ('announcement-repository', 'update-binary-greeting-location', ()),
        ('location-call-handling', 'GET',
         '/telephony/config/locations/{locationId}/outgoingPermission/digitPatterns/{digitPatternId}'):
            ('location-call-handling', 'get-outgoing-digit-pattern-by-id', ()),
        ('call-settings-for-me', 'GET', '/telephony/config/people/me/settings/executive/callFiltering/criteria/{id}'):
            ('call-settings-for-me', 'get-user-executive-filtering-criteria', ()),
        ('call-settings-for-me', 'PUT', '/telephony/config/people/me/settings/executive/callFiltering/criteria/{id}'):
            ('call-settings-for-me', 'update-user-executive-filtering-criteria', ()),
        ('call-settings-for-me', 'GET', '/telephony/config/people/me/settings/priorityAlert/criteria/{id}'):
            ('call-settings-for-me', 'get-priority-alert-criteria', ()),
        ('call-settings-for-me', 'GET', '/telephony/config/people/me/settings/selectiveAccept/criteria/{id}'):
            ('call-settings-for-me', 'get-selective-accept-user-criteria', ()),
        ('call-settings-for-me', 'GET', '/telephony/config/people/me/settings/selectiveReject/criteria/{id}'):
            ('call-settings-for-me', 'get-selective-reject-user-criteria', ()),
        ('call-settings-for-me', 'GET', '/telephony/config/people/me/settings/sequentialRing/criteria/{id}'):
            ('call-settings-for-me', 'get-sequential-ring-user-criteria', ()),
        ('call-settings-for-me', 'PUT', '/telephony/config/people/me/settings/sequentialRing/criteria/{id}'):
            ('call-settings-for-me', 'update-sequential-ring-user-criteria', ()),
        ('call-settings-for-me', 'GET', '/telephony/config/people/me/settings/simultaneousRing/criteria/{id}'):
            ('call-settings-for-me', 'get-my-simultaneous-ring-criteria', ()),
        ('call-settings-for-me', 'PUT', '/telephony/config/people/me/settings/simultaneousRing/criteria/{id}'):
            ('call-settings-for-me', 'update-my-simultaneous-ring-criteria', ()),
        ('user-call', 'GET', '/telephony/config/people/{personId}/executive/callFiltering/criteria/{id}'):
            ('user-call', 'get-person-executive-filtering-criteria', ()),
        ('user-call', 'PUT', '/telephony/config/people/{personId}/executive/callFiltering/criteria/{id}'):
            ('user-call', 'update-person-executive-filtering-criteria', ()),
        # The person's Webex Calling apps as a whole, where the others take one application ID.
        ('user-call', 'GET', '/telephony/config/people/{personId}/applications/members'):
            ('user-call', 'get-shared-line-appearance-members-apps', ()),
        ('user-call', 'GET', '/telephony/config/people/{personId}/applications/availableMembers'):
            ('user-call', 'search-shared-line-appearance-members-apps', ()),
        ('user-call', 'PUT', '/telephony/config/people/{personId}/applications/members'):
            ('user-call', 'update-shared-line-appearance-members-apps', ()),
        # Listed twice under two names; the first listing's name is the less clear one.
        ('call-settings-for-me', 'GET', '/telephony/config/people/me/settings/personalAssistant'):
            ('call-settings-for-me', 'get-personal-assistant', ()),
        ('call-settings-for-me', 'PUT', '/telephony/config/people/me/settings/personalAssistant'):
            ('call-settings-for-me', 'update-personal-assistant', ()),
        ('device-call', 'PUT', '/telephony/config/devices/{deviceId}/dynamicSettings'):
            ('device-call', 'update-dynamic-settings', ()),
        ('device-call', 'POST', '/telephony/config/jobs/devices/dynamicDeviceSettings'):
            ('device-call', 'update-dynamic-settings-across-org-location', ()),
    },
    'Webex Contact Center': {
        ('agent-summaries', 'POST', '/generated-summaries/search'): ('agent-summaries', 'search', ()),
        ('journey-profile-creation-insights', 'GET',
         '/v1/api/progressive-profile-view/workspace-id/{workspaceId}/identity/{identity}/template-name/{templateName}'):
            ('journey-profile-creation-insights', 'get-historic-view-template-name-by-identity', ()),
        ('flow', 'GET', '/flow-store/{orgId}/project/{projectId}/flows/{flowId}:export'): ('flow', 'export-legacy', ()),
        ('flow', 'POST', '/flow-store/{orgId}/project/{projectId}/flows:import'): ('flow', 'import-legacy', ()),
        ('contact-service-queue', 'GET', '/organization/{orgid}/contact-service-queue/by-skill-profile-id/{id}'):
            ('contact-service-queue', 'list-by-skill-profile', ('list-skill-csqs-skill-profile',)),
        ('contact-service-queue', 'POST', '/organization/{orgid}/contact-service-queue/delete-reference'):
            ('contact-service-queue', 'delete-references', ('delete-csq-references',)),
        ('contact-service-queue', 'POST', '/organization/{orgid}/contact-service-queue/fetch-manually-assignable-queues'):
            ('contact-service-queue', 'list-manually-assignable', ('list-manually-assignable-csqs',)),
        ('contact-service-queue', 'GET', '/organization/{orgid}/contact-service-queue/{id}/incoming-references'):
            ('contact-service-queue', 'list-references', ('list-csq-references-id',)),
        ('contact-service-queue', 'GET', '/organization/{orgid}/v2/contact-service-queue/by-user-id/{userid}/agent-based-queues'):
            ('contact-service-queue', 'list-agent-based', ()),
        ('contact-service-queue', 'GET', '/organization/{orgid}/v2/contact-service-queue/by-user-id/{userid}/skill-based-queues'):
            ('contact-service-queue', 'list-skill-based', ()),
        ('contact-service-queue', 'GET', '/organization/{orgid}/v2/contact-service-queue/by-user-id/{userid}/team-based-queues'):
            ('contact-service-queue', 'list-team-based', ()),
        ('contact-service-queue', 'POST', '/organization/{orgid}/contact-service-queue/fetch-by-dynamic-skills-and-skillProfile'):
            ('contact-service-queue', 'list-by-dynamic-skills', ('list-csqs-skills-profile',)),
        ('contact-service-queue', 'POST', '/organization/{orgid}/contact-service-queue/fetch-by-userId-skillProfileId'):
            ('contact-service-queue', 'list-by-user-skill-profile', ('list-csqs-user-profile',)),
        ('outdial-ani', 'GET', '/organization/{orgid}/outdial-ani/entry'):
            ('outdial-ani', 'list-entries', ('list-entry',)),
        ('outdial-ani', 'POST', '/organization/{orgid}/outdial-ani/{outDialAniId}/entry/bulk'):
            ('outdial-ani', 'bulk-save-entries', ('bulk-save-entry',)),
        ('outdial-ani', 'GET', '/organization/{orgid}/v2/outdial-ani/{outDialAniId}/entry'):
            ('outdial-ani', 'list-entries-for-ani', ()),
        ('call-monitoring', 'POST', '/v1/monitor'):
            ('call-monitor', 'create', ('create-request',)),
        ('call-monitoring', 'POST', '/v1/monitor/{taskId}/bargeIn'):
            ('call-monitor', 'barge-in', ('barge-in-request',)),
        ('call-monitoring', 'POST', '/v1/monitor/{interactionId}/coach'):
            ('call-monitor', 'whisper-coach', ('whisper-coach-request',)),
        ('call-monitoring', 'POST', '/v1/monitor/{taskId}/hold'):
            ('call-monitor', 'hold', ('hold-request',)),
        ('call-monitoring', 'POST', '/v1/monitor/{taskId}/unhold'):
            ('call-monitor', 'unhold', ('unhold-request',)),
        ('call-monitoring', 'POST', '/v1/monitor/{taskId}/end'):
            ('call-monitor', 'end', ('end-request',)),
        ('call-monitoring', 'DELETE', '/v1/monitor/{requestId}'):
            ('call-monitor', 'delete', ('delete-request',)),
        ('call-monitoring', 'GET', '/v1/monitor/sessions'):
            ('call-monitor', 'list-sessions', ('get-sessions',)),
        ('call-monitoring-request', 'POST', '/organization/{orgid}/call-monitoring'):
            ('call-monitoring-config', 'create', ()),
        ('call-monitoring-request', 'POST', '/organization/{orgid}/call-monitoring/delete-reference'):
            ('call-monitoring-config', 'delete-references', ()),
        ('call-monitoring-request', 'GET', '/organization/{orgid}/call-monitoring/{id}'):
            ('call-monitoring-config', 'get', ()),
        ('call-monitoring-request', 'PUT', '/organization/{orgid}/call-monitoring/{id}'):
            ('call-monitoring-config', 'update', ()),
        ('call-monitoring-request', 'DELETE', '/organization/{orgid}/call-monitoring/{id}'):
            ('call-monitoring-config', 'delete', ()),
        ('call-monitoring-request', 'PATCH', '/organization/{orgid}/call-monitoring/{id}'):
            ('call-monitoring-config', 'patch', ()),
        ('call-monitoring-request', 'GET', '/organization/{orgid}/v2/call-monitoring'):
            ('call-monitoring-config', 'list', ()),
        ('users', 'GET', '/organization/{orgid}/user/by-call-monitoring-id/{id}'):
            ('users', 'list-by-call-monitoring-config', ('list-call-monitoring-id',)),
        ('users', 'POST', '/organization/{orgid}/user/fetch-user-details-by-ids'):
            ('users', 'list-by-ids', ('get-ids',)),
        ('users', 'PATCH', '/organization/{orgid}/user/bulk/update-dynamic-skill/{skillId}'):
            ('users', 'bulk-partial-update-dynamic-skills', ('bulk-update-dynamic-skills',)),
        ('tasks', 'POST', '/v1/tasks/{taskId}/unhold'):
            ('tasks', 'unhold', ('resume',)),
        ('tasks', 'POST', '/v2/tasks/{taskId}/messages'):
            ('tasks', 'append-message', ()),
        ('tasks', 'POST', '/v1/tasks/{taskId}/pause'):
            ('tasks', 'pause-digital', ()),
        ('tasks', 'POST', '/v1/tasks/{taskId}/resume'):
            ('tasks', 'resume-digital', ()),
        ('agent-personal-greeting-files', 'POST', '/organization/{orgid}/v2/agent-personal-greeting'):
            ('agent-personal-greeting-files', 'create', ('create-v2-api',)),
        ('agent-personal-greeting-files', 'POST', '/organization/{orgid}/agent-personal-greeting/delete-reference'):
            ('agent-personal-greeting-files', 'delete-references', ()),
        ('agent-personal-greeting-files', 'GET', '/organization/{orgid}/v2/agent-personal-greeting/{id}'):
            ('agent-personal-greeting-files', 'get-id', ('get-id-v2-api',)),
        ('agent-personal-greeting-files', 'PUT', '/organization/{orgid}/v2/agent-personal-greeting/{id}'):
            ('agent-personal-greeting-files', 'update-id', ('update-id-v2-api',)),
        ('agent-personal-greeting-files', 'DELETE', '/organization/{orgid}/v2/agent-personal-greeting/{id}'):
            ('agent-personal-greeting-files', 'delete-id', ('delete-id-v2-api',)),
        ('agent-personal-greeting-files', 'PATCH', '/organization/{orgid}/v2/agent-personal-greeting/{id}'):
            ('agent-personal-greeting-files', 'patch-id', ('patch-id-v2-api',)),
        ('activities', 'GET', '/{orgId}/project/{projectId}/v2/activities'):
            ('activities', 'list-definitions', ()),
        ('activities', 'GET', '/{orgId}/project/{projectId}/v2/activities/{activityName}'):
            ('activities', 'describe', ()),
        ('activities', 'GET', '/{orgId}/project/{projectId}/v2/activities/{activityName}/inputs/{inputName}/choices'):
            ('activities', 'get-input-choices', ()),
        ('events', 'GET', '/{orgId}/project/{projectId}/v2/event-specifications'):
            ('events', 'list-specifications', ()),
        ('flows', 'GET', '/flow-store/{orgId}/project/{projectId}/flows'):
            ('flow', 'list', ()),
        ('flows', 'POST', '/flow-store/{orgId}/project/{projectId}/flows/{flowId}:publish'):
            ('flow', 'publish', ()),
        ('flows', 'POST', '/flow-store/{orgId}/project/{projectId}/flows/{flowId}:lock'):
            ('flow', 'lock', ()),
        ('flows', 'POST', '/flow-store/{orgId}/project/{projectId}/flows/{flowId}:unlock'):
            ('flow', 'unlock', ()),
        ('flows', 'POST', '/flow-store/{orgId}/project/{projectId}/v2/flows:validate'):
            ('flow', 'validate', ()),
        ('flows', 'POST', '/flow-store/{orgId}/project/{projectId}/v2/flows:import'):
            ('flow', 'import', ()),
        ('flows', 'GET', '/flow-store/{orgId}/project/{projectId}/v2/flows/{flowId}'):
            ('flow', 'get', ()),
        ('flows', 'POST', '/flow-store/{orgId}/project/{projectId}/v2/flows/{flowId}'):
            ('flow', 'save-draft', ()),
        ('flows', 'PATCH', '/flow-store/{orgId}/project/{projectId}/v2/flows/{flowId}'):
            ('flow', 'patch-draft', ()),
        ('flows', 'GET', '/flow-store/{orgId}/project/{projectId}/v2/flows/{flowId}:validate'):
            ('flow', 'validate-draft', ()),
        ('flows', 'GET', '/flow-store/{orgId}/project/{projectId}/v2/flows/{flowId}:export'):
            ('flow', 'export', ()),
        ('flows', 'GET', '/{orgId}/project/{projectId}/flows'):
            ('flow', 'list', ()),
        ('flows', 'POST', '/{orgId}/project/{projectId}/flows/{flowId}:publish'):
            ('flow', 'publish', ()),
        ('flows', 'POST', '/{orgId}/project/{projectId}/flows/{flowId}:lock'):
            ('flow', 'lock', ()),
        ('flows', 'POST', '/{orgId}/project/{projectId}/flows/{flowId}:unlock'):
            ('flow', 'unlock', ()),
        ('flows', 'POST', '/{orgId}/project/{projectId}/v2/flows:validate'):
            ('flow', 'validate', ()),
        ('flows', 'POST', '/{orgId}/project/{projectId}/v2/flows:import'):
            ('flow', 'import', ()),
        ('flows', 'GET', '/{orgId}/project/{projectId}/v2/flows/{flowId}'):
            ('flow', 'get', ()),
        ('flows', 'POST', '/{orgId}/project/{projectId}/v2/flows/{flowId}'):
            ('flow', 'save-draft', ()),
        ('flows', 'PATCH', '/{orgId}/project/{projectId}/v2/flows/{flowId}'):
            ('flow', 'patch-draft', ()),
        ('flows', 'GET', '/{orgId}/project/{projectId}/v2/flows/{flowId}:validate'):
            ('flow', 'validate-draft', ()),
        ('flows', 'GET', '/{orgId}/project/{projectId}/v2/flows/{flowId}:export'):
            ('flow', 'export', ()),
        ('flows', 'GET', '/{orgId}/project/{projectId}/flows:search'):
            ('flow', 'search', ()),
        ('flows', 'DELETE', '/{orgId}/project/{projectId}/flows/{flowId}'):
            ('flow', 'delete', ()),
        ('functions', 'GET', '/v1/{orgId}/functions'):
            ('functions', 'list', ()),
        ('functions', 'POST', '/v1/{orgId}/functions'):
            ('functions', 'create', ()),
        ('functions', 'GET', '/v1/{orgId}/functions/{id}'):
            ('functions', 'get', ()),
        ('functions', 'PUT', '/v1/{orgId}/functions/{id}'):
            ('functions', 'update', ()),
        ('functions', 'DELETE', '/v1/{orgId}/functions/{id}'):
            ('functions', 'delete', ()),
        ('functions', 'POST', '/v1/{orgId}/functions:import'):
            ('functions', 'import', ()),
        ('functions', 'POST', '/v1/{orgId}/functions/{id}:unlock'):
            ('functions', 'unlock', ()),
        ('functions', 'POST', '/v1/{orgId}/functions/{id}:lock'):
            ('functions', 'lock', ()),
        ('functions', 'POST', '/v1/{orgId}/functions/{id}:test'):
            ('functions', 'test', ()),
        ('functions', 'POST', '/v1/{orgId}/functions/{id}:publish'):
            ('functions', 'publish', ()),
        ('functions', 'POST', '/v1/{orgId}/functions/{id}:export'):
            ('functions', 'export', ()),
        ('legacy-flows', 'GET', '/flow-store/{orgId}/project/{projectId}/flows/{flowId}:export'):
            ('flow', 'export-legacy', ()),
        ('legacy-flows', 'POST', '/flow-store/{orgId}/project/{projectId}/flows:import'):
            ('flow', 'import-legacy', ()),
        ('templates', 'GET', '/templates'):
            ('templates', 'list-flow', ()),
        ('templates', 'GET', '/templates/{id}'):
            ('templates', 'get-flow', ()),
        ('usage-reports', 'GET', '/v1/usage-reports/resource-types'):
            ('usage-reports', 'list-resource-types', ()),
        ('activities', 'GET', '/flow-store/{orgId}/project/{projectId}/v2/activities'):
            ('activities', 'list-definitions', ()),
        ('activities', 'GET', '/flow-store/{orgId}/project/{projectId}/v2/activities/{activityName}'):
            ('activities', 'describe', ()),
        ('activities', 'GET', '/flow-store/{orgId}/project/{projectId}/v2/activities/{activityName}/inputs/{inputName}/choices'):
            ('activities', 'get-input-choices', ()),
        ('events', 'GET', '/flow-store/{orgId}/project/{projectId}/v2/event-specifications'):
            ('events', 'list-specifications', ()),
        ('functions', 'GET', '/v1/{orgId}/functions/options'):
            ('functions', 'list-options', ()),
        ('templates', 'GET', '/flow-store/{orgId}/project/{projectId}/v2/templates'):
            ('templates', 'list-flow', ()),
        ('templates', 'GET', '/flow-store/{orgId}/project/{projectId}/v2/templates/{id}'):
            ('templates', 'get-flow', ()),
        ('usage-reports', 'POST', '/v1/usage-reports'):
            ('usage-reports', 'create', ()),
        ('usage-reports', 'GET', '/v1/usage-reports'):
            ('usage-reports', 'list', ()),
        ('usage-reports', 'GET', '/v1/usage-reports/{reportId}'):
            ('usage-reports', 'get', ()),
        ('usage-reports', 'DELETE', '/v1/usage-reports/{reportId}'):
            ('usage-reports', 'delete', ()),
        ('usage-reports', 'GET', '/v1/usage-reports/{fileId}/download'):
            ('usage-reports', 'download-file', ()),
        # From codegen/supplemental: the group already says "knowledge base".
        ('ai-agent-kb', 'GET', '/api/v1/knowledgeBases/'): ('ai-agent-kb', 'list', ()),
        ('ai-agent-kb', 'POST', '/api/v1/knowledgeBases/'): ('ai-agent-kb', 'create', ()),
        ('ai-agent-kb', 'PUT', '/api/v1/knowledgeBases/{kbId}/'): ('ai-agent-kb', 'update', ()),
        ('ai-agent-kb', 'DELETE', '/api/v1/knowledgeBases/{kbId}/'): ('ai-agent-kb', 'delete', ()),
        ('ai-agent-kb', 'GET', '/api/v1/kbCategories/'): ('ai-agent-kb', 'list-categories', ()),
        ('ai-agent-kb', 'POST', '/api/v1/kbCategories/'): ('ai-agent-kb', 'create-category', ()),
        ('ai-agent-kb', 'DELETE', '/api/v1/kbCategories/{categoryId}/'): ('ai-agent-kb', 'delete-category', ()),
        ('ai-agent-kb', 'GET', '/api/v1/kbDocuments/'): ('ai-agent-kb', 'list-documents', ()),
        ('ai-agent-kb', 'POST', '/api/v1/kbDocuments/upload/'): ('ai-agent-kb', 'upload', ()),
        ('ai-agent-kb', 'GET', '/api/v1/kbDocuments/{documentId}/'): ('ai-agent-kb', 'get-document', ()),
        ('ai-agent-kb', 'DELETE', '/api/v1/kbDocuments/{documentId}/'): ('ai-agent-kb', 'delete-document', ()),
        ('ai-agent-kb', 'POST', '/api/v1/kbDocuments/{documentId}/approve_ingestion/'):
            ('ai-agent-kb', 'approve-ingestion', ()),
    },
    'Webex Device': {
        ('device-call', 'PUT', '/telephony/config/devices/{deviceId}/dynamicSettings'):
            ('device-call', 'update-dynamic-settings', ()),
        ('device-call', 'POST', '/telephony/config/jobs/devices/dynamicDeviceSettings'):
            ('device-call', 'update-dynamic-settings-across-org-location', ()),
    },
    'Webex Meetings': {
        ('invitees', 'POST', '/meetingInvitees/bulkInsert'): ('invitees', 'bulk-create', ()),
    },
    'Webex Messaging': {
        ('hybrid-data-security', 'GET', '/hds/organizations/{organizationId}'):
            ('hds', 'get-org', ()),
        ('hybrid-data-security', 'GET', '/hds/organizations/{organizationId}/clusters'):
            ('hds', 'list-clusters-org', ()),
        ('hybrid-data-security', 'GET', '/hds/clusters/{clusterId}'):
            ('hds', 'get-cluster', ()),
        ('hybrid-data-security', 'GET', '/hds/clusters/{clusterId}/nodes'):
            ('hds', 'list-nodes-cluster', ()),
        ('hybrid-data-security', 'GET', '/hds/nodes/{nodeId}'):
            ('hds', 'get-node', ()),
        ('hybrid-data-security', 'GET', '/hds/organizations/{organizationId}/database'):
            ('hds', 'get-database-config-org', ()),
        ('hybrid-data-security', 'GET', '/hds/organizations/{organizationId}/tenants'):
            ('hds', 'list-tenants-org', ()),
        ('hybrid-data-security', 'GET', '/hds/nodes/{nodeId}/alarms'):
            ('hds', 'get-alarms-node', ()),
        ('hybrid-data-security', 'GET', '/hds/testResults/nodes/{nodeId}/networkTest'):
            ('hds', 'get-test-results-node', ()),
        ('hybrid-data-security', 'GET', '/hds/nodes/{nodeId}/resourceUsage'):
            ('hds', 'get-usage-node', ()),
        ('hybrid-data-security', 'GET', '/hds/clusters/{clusterId}/availability'):
            ('hds', 'get-availability-cluster', ()),
        ('hds', 'GET', '/hds/testResults/nodes/{nodeId}/networkTest'):
            ('hds', 'get-test-results-node', ()),
        ('hds', 'GET', '/hds/clusters/{clusterId}'):
            ('hds', 'get-cluster', ()),
        ('hds', 'GET', '/hds/organizations/{organizationId}'):
            ('hds', 'get-org', ()),
        ('hds', 'GET', '/hds/nodes/{nodeId}'):
            ('hds', 'get-node', ()),
        ('hds', 'GET', '/hds/organizations/{organizationId}/database/details'):
            ('hds', 'get-database-org', ()),
        ('hds', 'GET', '/hds/organizations/{organizationId}/multiTenant'):
            ('hds', 'get-multi-tenant-org', ()),
        ('hds', 'GET', '/hds/clusters/{clusterId}/availability'):
            ('hds', 'get-availability-cluster', ()),
        ('hds', 'GET', '/hds/organizations/{organizationId}/database'):
            ('hds', 'get-database-config-org', ()),
        ('hds', 'GET', '/hds/organizations/{organizationId}/tenants'):
            ('hds', 'list-tenants-org', ()),
        ('hds', 'GET', '/hds/clusters/{clusterId}/nodes'):
            ('hds', 'list-nodes-cluster', ()),
        ('hds', 'GET', '/hds/organizations/{organizationId}/clusters'):
            ('hds', 'list-clusters-org', ()),
        ('hds', 'GET', '/hds/nodes/{nodeId}/alarms'):
            ('hds', 'get-alarms-node', ()),
        ('hds', 'GET', '/hds/nodes/{nodeId}/resourceUsage'):
            ('hds', 'get-usage-node', ()),
    },
}

GROUP_ALIASES = {
    'Webex Contact Center': {'flow': ['flows'], 'call-monitor': ['call-monitoring']},
    'Webex Messaging': {'hds': ['hybrid-data-security']},
}

# Help text for groups whose generated "<Group> commands" summary would not
# tell them apart from a similarly named group.
GROUP_DESCRIPTIONS = {
    'Webex Contact Center': {
        'call-monitor': 'Live call monitoring sessions: start, barge in, coach, hold, and end',
        'call-monitoring-config': 'Saved call monitoring configurations',
        # From codegen/supplemental; the names must say these are not ai-assistant or ai-feature.
        'ai-agent': 'AI Agent Studio agents, tools, publishing, export (unsupported private API)',
        'ai-agent-session': 'AI Agent Studio sessions and messages (unsupported private API)',
        'ai-agent-transcript': 'AI Agent Studio audited transcript reads (unsupported private API)',
        'ai-agent-kb': 'AI Agent Studio knowledge bases, categories and documents (unsupported private API)',
    },
}

# The get/delete/patch/update-id names that shipped before they were shortened.
# Only these stay as aliases; shortened names for newer endpoints never existed
# with the suffix, so aliasing them would add names nobody has used.
RELEASED_ID_ALIASES = {
    'Webex Contact Center': {
        'address-book': {'delete-id', 'get-id', 'update-id'},
        'agent-personal-greeting-files': {'delete-id', 'get-id', 'patch-id', 'update-id'},
        'ai-feature': {'get-id', 'patch-id'},
        'asset': {'delete-id', 'get-id', 'patch-id', 'update-id'},
        'audio-files': {'delete-id', 'get-id', 'patch-id', 'update-id'},
        'auto-csat': {'get-id', 'update-id'},
        'auxiliary-code': {'delete-id', 'get-id', 'update-id'},
        'business-hour': {'delete-id', 'get-id', 'update-id'},
        'channel': {'delete-id', 'get-id', 'patch-id', 'update-id'},
        'contact-number': {'delete-id', 'get-id', 'update-id'},
        'contact-service-queue': {'delete-id', 'get-id', 'update-id'},
        'desktop-layout': {'delete-id', 'get-id', 'update-id'},
        'desktop-profile': {'delete-id', 'get-id', 'update-id'},
        'dial-plan': {'delete-id', 'get-id', 'update-id'},
        'entry-point': {'delete-id', 'get-id', 'update-id'},
        'generated-summaries': {'get-id', 'update-id'},
        'global-variables': {'delete-id', 'get-id', 'update-id'},
        'holiday-list': {'delete-id', 'get-id', 'update-id'},
        'multimedia-profile': {'delete-id', 'get-id', 'update-id'},
        'outdial-ani': {'delete-id', 'get-id', 'update-id'},
        'overrides': {'delete-id', 'get-id', 'update-id'},
        'resource-collection': {'delete-id', 'get-id', 'update-id'},
        'site': {'delete-id', 'get-id', 'update-id'},
        'skill': {'delete-id', 'get-id', 'update-id'},
        'skill-profile': {'delete-id', 'get-id', 'update-id'},
        'team': {'delete-id', 'get-id', 'update-id'},
        'user-profiles': {'delete-id', 'get-id', 'update-id'},
        'users': {'get-id', 'patch-id', 'update-id'},
        'work-types': {'delete-id', 'get-id', 'update-id'},
    },
}

# Place user-facing commands by product while retaining upstream collections.
COLLECTION_MOVES = {("Webex Admin", "metrics"): "Webex Cloud Calling"}

# The group a route only the OpenAPI specs have joins, by the start of its path,
# where its tag would put it elsewhere. Commands for the signed-in user's own
# calls are in call-controls-for-me, as the overrides above place them.
OPENAPI_ROUTE_GROUPS = {
    "Webex Cloud Calling": {"/telephony/calls/members/me/": "call-controls-for-me"},
}

# Drop these duplicate source requests in favor of the listed request.
# Preserve the replacement request's body and query contract (not just its URL).
# Fail extraction if a replacement disappears in a future collection refresh.
SUPERSEDED_ROUTES = {
    "Webex Contact Center": {
        ('flow', 'GET', '/flow-store/{orgId}/project/{projectId}/flows'):
            ('GET', '/{orgId}/project/{projectId}/flows'),
        ('flow', 'POST', '/flow-store/{orgId}/project/{projectId}/flows/{flowId}:publish'):
            ('POST', '/{orgId}/project/{projectId}/flows/{flowId}:publish'),
        ('activities', 'GET', '/flow-store/{orgId}/project/{projectId}/v2/activities'):
            ('GET', '/{orgId}/project/{projectId}/v2/activities'),
        ('activities', 'GET', '/flow-store/{orgId}/project/{projectId}/v2/activities/{activityName}'):
            ('GET', '/{orgId}/project/{projectId}/v2/activities/{activityName}'),
        ('activities', 'GET', '/flow-store/{orgId}/project/{projectId}/v2/activities/{activityName}/inputs/{inputName}/choices'):
            ('GET', '/{orgId}/project/{projectId}/v2/activities/{activityName}/inputs/{inputName}/choices'),
        ('events', 'GET', '/flow-store/{orgId}/project/{projectId}/v2/event-specifications'):
            ('GET', '/{orgId}/project/{projectId}/v2/event-specifications'),
        ('flows', 'GET', '/flow-store/{orgId}/project/{projectId}/flows'):
            ('GET', '/{orgId}/project/{projectId}/flows'),
        ('flows', 'POST', '/flow-store/{orgId}/project/{projectId}/flows/{flowId}:publish'):
            ('POST', '/{orgId}/project/{projectId}/flows/{flowId}:publish'),
        ('flows', 'POST', '/flow-store/{orgId}/project/{projectId}/flows/{flowId}:lock'):
            ('POST', '/{orgId}/project/{projectId}/flows/{flowId}:lock'),
        ('flows', 'POST', '/flow-store/{orgId}/project/{projectId}/flows/{flowId}:unlock'):
            ('POST', '/{orgId}/project/{projectId}/flows/{flowId}:unlock'),
        ('flows', 'POST', '/flow-store/{orgId}/project/{projectId}/v2/flows:validate'):
            ('POST', '/{orgId}/project/{projectId}/v2/flows:validate'),
        ('flows', 'POST', '/flow-store/{orgId}/project/{projectId}/v2/flows:import'):
            ('POST', '/{orgId}/project/{projectId}/v2/flows:import'),
        ('flows', 'GET', '/flow-store/{orgId}/project/{projectId}/v2/flows/{flowId}'):
            ('GET', '/{orgId}/project/{projectId}/v2/flows/{flowId}'),
        ('flows', 'POST', '/flow-store/{orgId}/project/{projectId}/v2/flows/{flowId}'):
            ('POST', '/{orgId}/project/{projectId}/v2/flows/{flowId}'),
        ('flows', 'PATCH', '/flow-store/{orgId}/project/{projectId}/v2/flows/{flowId}'):
            ('PATCH', '/{orgId}/project/{projectId}/v2/flows/{flowId}'),
        ('flows', 'GET', '/flow-store/{orgId}/project/{projectId}/v2/flows/{flowId}:validate'):
            ('GET', '/{orgId}/project/{projectId}/v2/flows/{flowId}:validate'),
        ('flows', 'GET', '/flow-store/{orgId}/project/{projectId}/v2/flows/{flowId}:export'):
            ('GET', '/{orgId}/project/{projectId}/v2/flows/{flowId}:export'),
        ('templates', 'GET', '/flow-store/{orgId}/project/{projectId}/v2/templates'):
            ('GET', '/templates'),
        ('templates', 'GET', '/flow-store/{orgId}/project/{projectId}/v2/templates/{id}'):
            ('GET', '/templates/{id}'),
        # The /v1 route answers 404; the journey group's other person routes are
        # all under /admin/v1.
        ('journey', 'PATCH', '/v1/api/person/remove-identities/workspace-id/{workspaceId}/person-id/{personId}'):
            ('PATCH', '/admin/v1/api/person/remove-identities/workspace-id/{workspaceId}/person-id/{personId}'),
    },
}
