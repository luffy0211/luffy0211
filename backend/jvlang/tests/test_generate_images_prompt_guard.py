from jvlang.agent_rpc.rpc_generate_images import _strengthen_clothing_prompt
from jvlang.services.ai_prompt_builder import build_edit_prompts


def test_agent_prompt_guard_prioritizes_product_clothing_over_reference():
    prompt = _strengthen_clothing_prompt("Original prompt", has_ref_image=True)

    assert "IMAGE 1 is the only source for the outfit" in prompt
    assert "Never copy clothing" in prompt
    assert "If IMAGE 3 conflicts with IMAGE 1, IMAGE 1 wins" in prompt
    assert prompt.endswith("Original prompt")


def test_note_prompts_do_not_let_reference_image_override_clothing():
    prompts = [item["prompt"] for item in build_edit_prompts("")]

    assert len(prompts) == 3
    for prompt in prompts:
        assert "Use IMAGE 3 only for background" in prompt
        assert "Never copy clothing" in prompt
        assert "IMAGE 1 always wins" in prompt
        assert "Only swap the person" not in prompt
