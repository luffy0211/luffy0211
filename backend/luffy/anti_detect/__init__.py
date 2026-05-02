try:
    from luffy.anti_detect.stealth import get_stealth_args, apply_stealth_scripts
    from luffy.anti_detect.fingerprint import get_latest_chrome_version, build_user_agent, build_user_agent_data
    from luffy.anti_detect.canvas_defense import apply_fingerprint_defense
    from luffy.anti_detect.human_input import (
        human_type, human_click, human_mouse_move, human_scroll, human_browse_behavior,
        random_delay, rand_int,
    )
    from luffy.anti_detect.exif import inject_exif, inject_exif_batch
    from luffy.anti_detect.warmup import warmup_session
except ImportError:
    from anti_detect.stealth import get_stealth_args, apply_stealth_scripts
    from anti_detect.fingerprint import get_latest_chrome_version, build_user_agent, build_user_agent_data
    from anti_detect.canvas_defense import apply_fingerprint_defense
    from anti_detect.human_input import (
        human_type, human_click, human_mouse_move, human_scroll, human_browse_behavior,
        random_delay, rand_int,
    )
    from anti_detect.exif import inject_exif, inject_exif_batch
    from anti_detect.warmup import warmup_session
