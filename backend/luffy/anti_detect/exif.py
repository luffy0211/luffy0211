"""
EXIF 元数据注入 — 为 AI 生成图片注入真实手机 EXIF 数据。

AI 生成的图片没有任何 EXIF 信息，这是一个强检测信号。
使用 piexif + PIL 注入完整 EXIF：IFD0（设备）+ Exif子IFD（曝光参数）+ GPS IFD（坐标）。
移植自 xhs-automation/note/publish/exif-inject.js。
"""

import logging
import os
import random
from datetime import datetime, timedelta

logger = logging.getLogger("anti_detect.exif")

# ── 设备库 ────────────────────────────────────────────────────────────────────

_DEVICES = [
    {"make": "Apple", "model": "iPhone 14 Pro", "software": "17.4.1", "focal_length": 6.86, "f_number": 1.78, "iso": 50, "focal_35mm": 24},
    {"make": "Apple", "model": "iPhone 15", "software": "17.5", "focal_length": 6.86, "f_number": 1.6, "iso": 64, "focal_35mm": 26},
    {"make": "Apple", "model": "iPhone 13", "software": "17.3.1", "focal_length": 5.1, "f_number": 1.6, "iso": 50, "focal_35mm": 26},
    {"make": "HUAWEI", "model": "NOH-AN00", "software": "NOH-AN00 12.0.0.195", "focal_length": 5.58, "f_number": 1.9, "iso": 50, "focal_35mm": 23},
    {"make": "HUAWEI", "model": "ALN-AL10", "software": "ALN-AL10 4.2.0.180", "focal_length": 7.0, "f_number": 1.4, "iso": 50, "focal_35mm": 24},
    {"make": "Xiaomi", "model": "2304FPN6DC", "software": "V14.0.28.0", "focal_length": 5.43, "f_number": 1.7, "iso": 100, "focal_35mm": 23},
    {"make": "OPPO", "model": "PFFM20", "software": "ColorOS 14", "focal_length": 5.59, "f_number": 1.8, "iso": 100, "focal_35mm": 24},
    {"make": "vivo", "model": "V2324A", "software": "OriginOS 4.0", "focal_length": 6.06, "f_number": 1.75, "iso": 64, "focal_35mm": 24},
    {"make": "samsung", "model": "SM-S9280", "software": "S9280ZCU1AXCA", "focal_length": 6.4, "f_number": 1.7, "iso": 50, "focal_35mm": 23},
]

# ── 地理位置库 —————————————————────────────────────────────────———————————————

_LOCATIONS = [
    {"lat": 31.23, "lon": 121.47, "city": "上海"},
    {"lat": 39.91, "lon": 116.40, "city": "北京"},
    {"lat": 23.13, "lon": 113.26, "city": "广州"},
    {"lat": 22.54, "lon": 114.06, "city": "深圳"},
    {"lat": 30.57, "lon": 104.07, "city": "成都"},
    {"lat": 30.29, "lon": 120.15, "city": "杭州"},
    {"lat": 32.06, "lon": 118.78, "city": "南京"},
    {"lat": 34.26, "lon": 108.94, "city": "西安"},
    {"lat": 29.56, "lon": 106.55, "city": "重庆"},
    {"lat": 36.07, "lon": 120.38, "city": "青岛"},
]


def _random_datetime() -> str:
    """生成随机但合理的拍摄时间（最近 1-7 天白天）。"""
    now = datetime.now()
    days_ago = random.randint(1, 7)
    hour = random.randint(8, 18)
    minute = random.randint(0, 59)
    second = random.randint(0, 59)
    dt = now - timedelta(days=days_ago, hours=abs(now.hour - hour))
    dt = dt.replace(hour=hour, minute=minute, second=second, microsecond=0)
    return dt.strftime("%Y:%m:%d %H:%M:%S")


def _decimal_to_dms(decimal: float) -> tuple:
    """十进制度数 → piexif DMS 格式 ((deg,1),(min,1),(sec*100,100))。"""
    abs_val = abs(decimal)
    deg = int(abs_val)
    min_float = (abs_val - deg) * 60
    minutes = int(min_float)
    sec = (min_float - minutes) * 60
    return ((deg, 1), (minutes, 1), (int(round(sec * 100)), 100))


def _to_rational(value: float, denominator: int = 100) -> tuple:
    """浮点数 → 有理数 (分子, 分母)。"""
    return (int(round(value * denominator)), denominator)


def inject_exif(image_path: str, device_make: str = None, city: str = None) -> bool:
    """为单张图片注入完整 EXIF 元数据（就地修改）。

    返回 True 表示注入成功，False 表示跳过（不影响发布）。
    """
    try:
        import piexif
        from PIL import Image
    except ImportError:
        logger.warning("piexif 或 Pillow 未安装，跳过 EXIF 注入")
        return False

    if not os.path.exists(image_path):
        logger.warning(f"[EXIF] 文件不存在: {image_path}")
        return False

    # 选择设备和位置
    device = random.choice(_DEVICES)
    if device_make:
        matching = [d for d in _DEVICES if d["make"].lower() == device_make.lower()]
        if matching:
            device = random.choice(matching)

    location = random.choice(_LOCATIONS)
    if city:
        matching = [l for l in _LOCATIONS if l["city"] == city]
        if matching:
            location = random.choice(matching)

    lat = location["lat"] + random.uniform(-0.01, 0.01)
    lon = location["lon"] + random.uniform(-0.01, 0.01)
    date_time = _random_datetime()
    iso_val = device["iso"] + random.randint(-10, 30)
    exposure_denom = random.randint(60, 500)

    try:
        # 确保是 JPEG
        img = Image.open(image_path)
        if img.format != "JPEG":
            img = img.convert("RGB")

        # 构建 EXIF 字典
        exif_dict = {
            "0th": {
                piexif.ImageIFD.Make: device["make"],
                piexif.ImageIFD.Model: device["model"],
                piexif.ImageIFD.Software: device["software"],
                piexif.ImageIFD.DateTime: date_time,
                piexif.ImageIFD.Orientation: 1,
                piexif.ImageIFD.XResolution: (72, 1),
                piexif.ImageIFD.YResolution: (72, 1),
                piexif.ImageIFD.ResolutionUnit: 2,
            },
            "Exif": {
                piexif.ExifIFD.DateTimeOriginal: date_time,
                piexif.ExifIFD.DateTimeDigitized: date_time,
                piexif.ExifIFD.ExposureTime: (1, exposure_denom),
                piexif.ExifIFD.FNumber: _to_rational(device["f_number"], 10),
                piexif.ExifIFD.ISOSpeedRatings: iso_val,
                piexif.ExifIFD.FocalLength: _to_rational(device["focal_length"]),
                piexif.ExifIFD.FocalLengthIn35mmFilm: device["focal_35mm"],
                piexif.ExifIFD.ColorSpace: 1,
                piexif.ExifIFD.WhiteBalance: 0,
                piexif.ExifIFD.ExposureMode: 0,
                piexif.ExifIFD.SceneCaptureType: 0,
            },
            "GPS": {
                piexif.GPSIFD.GPSLatitudeRef: "N" if lat >= 0 else "S",
                piexif.GPSIFD.GPSLatitude: _decimal_to_dms(lat),
                piexif.GPSIFD.GPSLongitudeRef: "E" if lon >= 0 else "W",
                piexif.GPSIFD.GPSLongitude: _decimal_to_dms(lon),
                piexif.GPSIFD.GPSAltitudeRef: 0,
                piexif.GPSIFD.GPSAltitude: (random.randint(5, 100), 1),
            },
        }

        exif_bytes = piexif.dump(exif_dict)
        img.save(image_path, "jpeg", exif=exif_bytes, quality=92)

        logger.info(f"[EXIF] 已注入: {device['make']} {device['model']}, {location['city']}, ISO {iso_val}, 1/{exposure_denom}s")
        return True

    except Exception as e:
        logger.warning(f"[EXIF] 注入失败: {e}，继续")
        return False


def inject_exif_batch(image_paths: list[str]) -> None:
    """批量注入 EXIF（同一批使用同一设备和城市，时间递增模拟连拍）。"""
    if not image_paths:
        return

    device = random.choice(_DEVICES)
    location = random.choice(_LOCATIONS)
    base_dt = _random_datetime()

    logger.info(f"[EXIF] 批量注入 {len(image_paths)} 张: {device['make']} {device['model']}, {location['city']}")

    for i, path in enumerate(image_paths):
        if i > 0:
            # 时间递增几秒模拟连拍
            parts = base_dt.split(":")
            second = int(parts[-1]) + i * random.randint(2, 8)
            carry = second // 60
            second = second % 60
            parts[-1] = str(second).zfill(2)
            if carry > 0:
                minute = int(parts[-2].split(" ")[-1]) + carry
                parts[-2] = parts[-2].rsplit(" ", 1)[0] + " " + str(min(59, minute)).zfill(2)
            adjusted_dt = ":".join(parts)
        else:
            adjusted_dt = base_dt

        _inject_single(image_paths[i], device, location, adjusted_dt)


def _inject_single(image_path: str, device: dict, location: dict, date_time: str) -> bool:
    """内部：用指定参数注入单张图片 EXIF。"""
    try:
        import piexif
        from PIL import Image
    except ImportError:
        return False

    if not os.path.exists(image_path):
        return False

    lat = location["lat"] + random.uniform(-0.01, 0.01)
    lon = location["lon"] + random.uniform(-0.01, 0.01)
    iso_val = device["iso"] + random.randint(-10, 30)
    exposure_denom = random.randint(60, 500)

    try:
        img = Image.open(image_path)
        if img.format != "JPEG":
            img = img.convert("RGB")

        exif_dict = {
            "0th": {
                piexif.ImageIFD.Make: device["make"],
                piexif.ImageIFD.Model: device["model"],
                piexif.ImageIFD.Software: device["software"],
                piexif.ImageIFD.DateTime: date_time,
                piexif.ImageIFD.Orientation: 1,
                piexif.ImageIFD.XResolution: (72, 1),
                piexif.ImageIFD.YResolution: (72, 1),
                piexif.ImageIFD.ResolutionUnit: 2,
            },
            "Exif": {
                piexif.ExifIFD.DateTimeOriginal: date_time,
                piexif.ExifIFD.DateTimeDigitized: date_time,
                piexif.ExifIFD.ExposureTime: (1, exposure_denom),
                piexif.ExifIFD.FNumber: _to_rational(device["f_number"], 10),
                piexif.ExifIFD.ISOSpeedRatings: iso_val,
                piexif.ExifIFD.FocalLength: _to_rational(device["focal_length"]),
                piexif.ExifIFD.FocalLengthIn35mmFilm: device["focal_35mm"],
                piexif.ExifIFD.ColorSpace: 1,
                piexif.ExifIFD.WhiteBalance: 0,
                piexif.ExifIFD.ExposureMode: 0,
                piexif.ExifIFD.SceneCaptureType: 0,
            },
            "GPS": {
                piexif.GPSIFD.GPSLatitudeRef: "N" if lat >= 0 else "S",
                piexif.GPSIFD.GPSLatitude: _decimal_to_dms(lat),
                piexif.GPSIFD.GPSLongitudeRef: "E" if lon >= 0 else "W",
                piexif.GPSIFD.GPSLongitude: _decimal_to_dms(lon),
                piexif.GPSIFD.GPSAltitudeRef: 0,
                piexif.GPSIFD.GPSAltitude: (random.randint(5, 100), 1),
            },
        }

        exif_bytes = piexif.dump(exif_dict)
        img.save(image_path, "jpeg", exif=exif_bytes, quality=92)
        return True
    except Exception as e:
        logger.warning(f"[EXIF] 注入失败 ({os.path.basename(image_path)}): {e}")
        return False
