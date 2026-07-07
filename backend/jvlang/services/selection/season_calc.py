import datetime

def calc_season_fit(season: str, peak_start_week: int, peak_end_week: int, today: datetime.date | None = None) -> int:
    """返回 0-100 的季节适配度分数"""
    if not season or season == "四季":
        return 60

    today = today or datetime.date.today()
    current_week = today.isocalendar().week

    def in_range(w, s, e):
        if s <= e:
            return s <= w <= e
        else:
            return w >= s or w <= e

    if in_range(current_week, peak_start_week, peak_end_week):
        if peak_start_week <= peak_end_week:
            progress = (current_week - peak_start_week) / max(1, peak_end_week - peak_start_week)
        else:
            progress = ((current_week - peak_start_week) % 52) / max(1, ((peak_end_week - peak_start_week) % 52))
        return int(100 - progress * 30)

    end_window_end = (peak_end_week + 4) % 52 or 52
    if in_range(current_week, peak_end_week + 1, end_window_end):
        return 50

    weeks_to_peak = (peak_start_week - current_week) % 52
    if weeks_to_peak <= 8:
        return int(30 + (8 - weeks_to_peak) * 5)

    return 0


def weeks_to_off_season(season: str, peak_end_week: int, today: datetime.date | None = None) -> int:
    if not season or season == "四季":
        return 52
    today = today or datetime.date.today()
    current_week = today.isocalendar().week
    end_window = (peak_end_week + 4) % 52 or 52
    if current_week <= end_window:
        return end_window - current_week
    return (end_window + 52) - current_week
