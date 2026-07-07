from jvlang.agent_rpc.rpc_generate_images import _strengthen_clothing_prompt
from jvlang.services.ai_prompt_builder import build_edit_prompts


def test_agent_prompt_guard_prioritizes_product_clothing_over_reference():
    prompt = _strengthen_clothing_prompt("Original prompt", has_ref_image=True)

    assert "IMAGE 1 is the only source for the outfit" in prompt
    assert "Never copy clothing" in prompt
    assert "If IMAGE 3 conflicts with IMAGE 1, IMAGE 1 wins" in prompt
    assert "Do not add trees, flowers, plants" in prompt
    assert "physically integrated into the existing scene" in prompt
    assert prompt.endswith("Original prompt")


def test_note_prompts_do_not_let_reference_image_override_clothing():
    prompts = [item["prompt"] for item in build_edit_prompts("", has_scene_reference=True)]

    assert len(prompts) == 3
    for prompt in prompts:
        assert "Use IMAGE 3 only for background" in prompt
        assert "Never copy clothing" in prompt
        assert "IMAGE 1 always wins" in prompt
        assert "Only swap the person" not in prompt
        assert "SCENE CONTRACT" in prompt
        assert "NO EXTRA OBJECTS" in prompt
        assert "Do not add trees, flowers, plants" in prompt
        assert "unless that exact object is already clearly visible in IMAGE 3" in prompt
        assert "visible ground plane" in prompt or "visible scene geometry" in prompt


def test_note_prompts_remove_object_specific_pose_triggers():
    prompts = [item["prompt"] for item in build_edit_prompts("", has_scene_reference=True)]
    joined = "\n".join(prompts)

    assert "touching a flower" not in joined
    assert "holding small flower" not in joined
    assert "by tree" not in joined
    assert "leaning against tree" not in joined


def test_note_prompts_without_scene_reference_do_not_reference_image_3():
    prompts = [item["prompt"] for item in build_edit_prompts("", has_scene_reference=False)]

    assert len(prompts) == 3
    for prompt in prompts:
        assert "No IMAGE 3 is provided" in prompt
        assert "IMAGE 3 is the scene" not in prompt
        assert "clearly visible in IMAGE 3" not in prompt
        assert "Use IMAGE 3 only" not in prompt
        assert "simple clean" in prompt
        assert "Do not add trees, flowers, plants" in prompt
