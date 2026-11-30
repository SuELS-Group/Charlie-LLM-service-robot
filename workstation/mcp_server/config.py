from functools import lru_cache
from pathlib import Path

from workstation_common import get_config, get_logger, load

config = load(Path(__file__).resolve().parent / 'config' / 'mcp_server.yaml')


@lru_cache(maxsize=1)
def scene_settings():
    """Use the same installed profile as the vision node for its switch and timeout."""
    try:
        return get_config('vision_node', 'vlm_processor', profile_key='model_profiles')
    except (FileNotFoundError, LookupError):
        return None
    except RuntimeError as exc:
        get_logger('mcp.perception').warning(f'Scene description unavailable: {exc}')
        return None
