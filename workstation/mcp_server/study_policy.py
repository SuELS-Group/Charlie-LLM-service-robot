"""Study-policy client. The robot owns the authoritative profile."""
import json
from mcp_server.config import scene_settings
from workstation_common.operation_mode import STATIONARY_SCAN, STATIONARY, STATIONARY_TOOLS, OPERATION_MODES, operation_mode as mode


def query_policy(tool=None, arguments=None, root=None):
    from action_interfaces.srv import ExecuteAction
    from mcp_server.ros_utils import call_service, response_status, response_message, STATUS_SUCCESS
    request = ExecuteAction.Request()
    request.action_type = 'validate_tool' if tool else 'summary'
    request.parameters = json.dumps({'tool': tool, 'arguments': arguments or {}, 'root_tool': root})
    response = call_service('/k2/study_policy', ExecuteAction, request, timeout_sec=2.)
    if response is None:
        return {}, ('STUDY_PROFILE_UNAVAILABLE', 'Robot study policy service is unavailable')
    try:
        summary = json.loads(getattr(response, 'result_data', '') or '{}')
        if not isinstance(summary, dict) or summary.get('mode') not in OPERATION_MODES:
            return {}, ('STUDY_PROFILE_UNAVAILABLE', 'Robot study policy response is unavailable or invalid')
        if summary['mode'] != mode():
            return {}, ('STUDY_PROFILE_UNAVAILABLE', 'Robot and workstation study modes do not match')
    except (ValueError, TypeError):
        return {}, ('STUDY_PROFILE_UNAVAILABLE', 'Study policy is unavailable')
    if response_status(response) != STATUS_SUCCESS:
        return summary, (summary.get('error_code', 'POLICY_DENIED'),
                         response_message(response, 'Study policy denied this action'))
    return summary, None


def check_tool(tool, arguments, root):
    try:
        active = mode()
        if active == STATIONARY:
            if tool not in STATIONARY_TOOLS:
                return 'STATIONARY_ACTION_UNAVAILABLE', 'This action is unavailable in stationary mode'
            # Conversation and read-only tools remain available while the robot starts.
            # Confirm both hosts agree before dispatching the one physical exception.
            if tool != STATIONARY_SCAN:
                return None
        if active == 'development':
            return None
    except ValueError as exc:
        return 'STUDY_PROFILE_UNAVAILABLE', str(exc)
    _, error = query_policy(tool, dict(arguments), root)
    if error and active == STATIONARY:
        return 'STATIONARY_SCAN_UNAVAILABLE', error[1]
    return error


def registry_view(registry):
    if 'get_scene_description' in registry:
        settings = scene_settings()
        if settings is None or not settings.enabled:
            registry = {name: tool for name, tool in registry.items() if name != 'get_scene_description'}
    active = mode()
    if active == 'development':
        return list(registry.values())
    if active == STATIONARY:
        allowed = STATIONARY_TOOLS
    else:
        summary, error = query_policy()
        if error:
            raise RuntimeError(error[1])
        allowed = set(summary.get('allowed_tools') or [])
    return [{**tool, 'meta': {**tool.get('meta', {}), 'allowed_in_mode': [active],
                'risk_level': 'physical' if name in {STATIONARY_SCAN, 'take_from_hand', 'give_to_person', 'move_to_waypoint'} else 'read_or_communication'}}
            for name, tool in registry.items() if name in allowed]
