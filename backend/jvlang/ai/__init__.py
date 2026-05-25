try:
    from jvlang.ai.api_client import chat, chat_vision, parse_json
    from jvlang.ai.note_copywriter import generate_note
    from jvlang.ai.image_utils import crop_to_3x4, list_images, pick_random_image
except ImportError:
    from ai.api_client import chat, chat_vision, parse_json
    from ai.note_copywriter import generate_note
    from ai.image_utils import crop_to_3x4, list_images, pick_random_image
