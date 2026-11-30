"""Deployment policy shared by the robot driver, robot actions and workstation."""
import os

STATIONARY = 'stationary'
OPERATION_MODES = frozenset({STATIONARY, 'development', 'study'})

# Only the predefined look-around scan may move hardware through MCP.
STATIONARY_SCAN = 'get_look_around_objects'
STATIONARY_PERCEPTION_ACTIONS = frozenset({STATIONARY_SCAN, 'get_visible_objects', 'get_tracked_people'})
STATIONARY_TOOLS = STATIONARY_PERCEPTION_ACTIONS | {
    'get_scene_description', 'get_identified_faces', 'forget_face',
    'query_knowledge_base', 'speak', 'current_time', 'current_date', 'battery_status',
    'current_weather', 'wiki_summary', 'store_memory', 'recall_memory',
    'get_persons', 'get_person_details', 'update_person_details', 'add_person_workflow',
    'get_waypoints', 'get_slam_mode', 'get_transport_state', 'get_study_profile',
    'report_empty_gripper', 'report_holding_gripper',
    'get_tools_registry', 'list_categories', 'list_tools_by_category',
}


def operation_mode():
    mode = os.environ.get('ROBOT_OPERATION_MODE', 'development')
    if mode not in OPERATION_MODES:
        raise ValueError(f'Unknown ROBOT_OPERATION_MODE {mode!r}. Expected one of {sorted(OPERATION_MODES)}')
    return mode
