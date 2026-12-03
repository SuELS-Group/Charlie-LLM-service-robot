import importlib.util
from pathlib import Path

import pytest

launch = pytest.importorskip('launch')
pytest.importorskip('launch_ros')
from launch_ros.utilities import evaluate_parameters, normalize_parameters


@pytest.mark.parametrize(('camera', 'topic'), [('head', 'image_raw'), ('gripper', 'image_rect_raw')])
def test_color_publisher_starts_with_requested_quality(camera, topic, monkeypatch, tmp_path):
    source = Path(__file__).resolve().parents[1] / 'launch' / 'rs_launch.py'
    spec = importlib.util.spec_from_file_location('camera_rs_launch', source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module.launch_ros.actions, 'Node', lambda **kwargs: kwargs)
    monkeypatch.setenv('ROS_LOG_DIR', str(tmp_path))

    context = launch.LaunchContext()
    context.launch_configurations.update(camera_name=camera, config_file="''")
    context.launch_configurations['color.image_raw.jpeg_quality'] = '75'
    key = f'.{camera}.color.{topic}.jpeg_quality'
    params = {'color.image_raw.jpeg_quality': module.LaunchConfiguration('color.image_raw.jpeg_quality')}

    def effective_quality():
        node, = module.launch_setup(context, params)
        evaluated = evaluate_parameters(context, normalize_parameters(node['parameters']))
        return {name: value for group in evaluated for name, value in group.items()}[key]

    assert effective_quality() == 75
    override = tmp_path / 'camera.yaml'
    override.write_text(f'{key}: 82\n')
    context.launch_configurations['config_file'] = str(override)
    assert effective_quality() == 82
