"""Print the distinct Ollama models used by this workstation's selected profiles."""
import sys
from pathlib import Path

WORKSTATION = Path(__file__).resolve().parents[1] / 'workstation'
sys.path.insert(0, str(WORKSTATION))
from workstation_common.config import load


def selected_models():
    planner = load(WORKSTATION / 'llm_node/config/llm.yaml', profile_key='model_profiles')
    vision = load(WORKSTATION / 'ament_ws/src/vision_node/config/vlm_processor.yaml', profile_key='model_profiles')
    knowledge = load(WORKSTATION / 'mcp_server/config/mcp_server.yaml')
    models = [planner.llm_model_fast, planner.llm_model_smart, knowledge.knowledge_embed_model]
    if planner.llm_rag_model:
        models.append(planner.llm_rag_model)
    if vision.enabled:
        models.append(vision.model.name)
    return list(dict.fromkeys(models))


if __name__ == '__main__':
    print(*selected_models(), sep='\n')
