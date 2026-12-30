"""Restore the saved training agent configuration for a checkpoint."""

from __future__ import annotations

from dataclasses import is_dataclass
from pathlib import Path


def apply_saved_agent_cfg(agent_cfg, checkpoint_file):
    """Merge ``<checkpoint_dir>/params/agent.yaml`` into ``agent_cfg`` in place."""
    params = Path(checkpoint_file).parent / "params" / "agent.yaml"
    if not params.is_file():
        return agent_cfg

    import yaml

    saved = yaml.unsafe_load(params.read_text(encoding="utf-8"))
    if not isinstance(saved, dict):
        return agent_cfg

    def merge(target, values):
        for key, value in values.items():
            if not hasattr(target, key):
                continue
            current = getattr(target, key)
            if is_dataclass(current) and isinstance(value, dict):
                merge(current, value)
            else:
                setattr(target, key, value)

    merge(agent_cfg, saved)
    return agent_cfg
