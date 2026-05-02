try:
    from luffy.ai.api_client import chat, chat_vision, parse_json
    from luffy.ai.note_copywriter import generate_note
    from luffy.ai.virtual_tryon import try_on_clothing
    from luffy.ai.scene_composer import compose_scene, batch_compose_scenes, pick_random_poses, build_pose_prompt
    from luffy.ai.image_utils import crop_to_3x4, list_images, pick_random_image
except ImportError:
    from ai.api_client import chat, chat_vision, parse_json
    from ai.note_copywriter import generate_note
    from ai.virtual_tryon import try_on_clothing
    from ai.scene_composer import compose_scene, batch_compose_scenes, pick_random_poses, build_pose_prompt
    from ai.image_utils import crop_to_3x4, list_images, pick_random_image
