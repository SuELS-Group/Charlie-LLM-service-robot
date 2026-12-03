# Developer onboarding

Start with the [architecture overview](high_level_documentation.md) and [installation guide](setup_project.md). The robot and workstation have separate ROS workspaces and Python environments.

## Source map

| Location | Responsibility |
| --- | --- |
| `controller/web/` | Controller routes and application lifecycle |
| `controller/static/` | Browser UI |
| `workstation/llm_node/` | Planner and conversation handling |
| `workstation/mcp_server/tools/` | Tools exposed to the planner |
| `workstation/workstation_common/` | Shared workstation configuration and data handling |
| `workstation/ament_ws/src/` | Workstation ROS packages |
| `robot/ros_ws/src/` | Robot ROS packages and interfaces |
| `robot/robot_common/` | Shared robot state and action support |
| `robot/assets/paper_tray/` | Printable paper-tray parts |

## Make a change

Use `scripts/create_ros2_node.sh` to scaffold a ROS node. Register services in `controller/config/nodes.json`; add shared ROS message, service, or action definitions under `robot/ros_ws/src/interfaces/`.

MCP tools live in category modules under `workstation/mcp_server/tools/`. Keep tool descriptions and argument metadata consistent with the ROS action they invoke. Hardware control remains in robot-side services.

Manage dependencies in the relevant `pyproject.toml` with `uv` and commit its updated lockfile. Rebuild with the appropriate workspace update script, then regenerate and deploy service files when service configuration changes.

## Verification

Behavior and safety tests live beside ROS packages, in `controller/test_*.py`, in `scripts/tests/`, and under `workstation/testing/`. Run the tests relevant to the change in the matching Python environment. Tests requiring ROS packages need their workspace sourced.

For example, the isolated knowledge-store suite needs no robot or model server:

```bash
workstation/.venv/bin/python -m pytest -q workstation/testing/rag
```

Keep regression tests for supported behavior and safety constraints. Put investigation results and change history in issues or commits. Documentation should describe how to use or understand the system.

### Comparing RAG answer models

For 46 questions, both models saw the same excerpts from the workstation's International Office index.
Four controlled cases supplied conflicting office hours or ambiguous appointment rooms. The final 16 questions
formed a separate validation set. Each model saw each case three times in randomized order on an RTX PRO 6000
Blackwell workstation. Ollama ran with warm models, thinking off, temperature zero, 8,192 context tokens and
a 32-token output limit. The case results include expected excerpt IDs, actual answers and median timings for
the individual model calls. [Download the bilingual comparison](../workstation/testing/rag/answer_model_comparison.csv).

Qwen3.5 2B and Gemma 4 26B both selected the expected excerpt for all 28 answerable questions. Of the 22
questions requiring a handoff, Qwen deferred eight and Gemma deferred 21. Gemma's partial answer supplied a
room number when the visitor also asked how many chairs were free. The agent sends requests with a second
explicit question to the normal planner after retrieval. With that check, the default path answered 27 of the
28 supported cases directly and handed all 22 insufficient-evidence cases to the planner.

In a separate text-input test with the workstation's configured model contexts, eight supported questions
ran twice through each agent path with real document retrieval. Median time to completed answer text was
0.61 seconds for Qwen followed by non-thinking Gemma and 2.18 seconds for the thinking planner. These
measurements cover text processing on this workstation. Voice capture, transcription and playback add time.
