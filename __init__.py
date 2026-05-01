"""ComfyUI node registration."""

from .comfyui_node import CharacterConsistencyAuditor

NODE_CLASS_MAPPINGS = {
    "CharacterConsistencyAuditor": CharacterConsistencyAuditor,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "CharacterConsistencyAuditor": "Character Consistency Auditor",
}

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
