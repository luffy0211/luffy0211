"""
图片切割工具 - 用于绕过 Seedance 人脸检测
将人物图片切割成3块，降低人脸识别准确度
"""
from PIL import Image
import io
import base64


def split_image_vertical(image_data: bytes) -> tuple[bytes, bytes, bytes]:
    """
    将图片垂直切割成3块（上、中、下）
    
    Args:
        image_data: 原始图片数据
        
    Returns:
        (top_data, middle_data, bottom_data): 三块图片的字节数据
    """
    img = Image.open(io.BytesIO(image_data))
    width, height = img.size
    
    # 计算切割位置
    third = height // 3
    
    # 切割成3块
    top = img.crop((0, 0, width, third))
    middle = img.crop((0, third, width, third * 2))
    bottom = img.crop((0, third * 2, width, height))
    
    # 转换为字节数据
    def img_to_bytes(image):
        buf = io.BytesIO()
        image.save(buf, format='PNG')
        return buf.getvalue()
    
    return img_to_bytes(top), img_to_bytes(middle), img_to_bytes(bottom)


def split_image_to_base64(image_data: bytes) -> tuple[str, str, str]:
    """
    将图片切割成3块并转换为 base64 data URL
    
    Args:
        image_data: 原始图片数据
        
    Returns:
        (top_url, middle_url, bottom_url): 三块图片的 base64 data URL
    """
    top, middle, bottom = split_image_vertical(image_data)
    
    def to_data_url(data):
        b64 = base64.b64encode(data).decode('utf-8')
        return f"data:image/png;base64,{b64}"
    
    return to_data_url(top), to_data_url(middle), to_data_url(bottom)
