"""
图像验证工具：检测生成图像的质量问题
用于自动重试机制
"""
import io
import base64
from PIL import Image
import numpy as np
from typing import Dict, List, Tuple


class ImageValidator:
    """验证生成图像是否符合要求"""
    
    @staticmethod
    def validate_hero_image(image_b64: str) -> Dict[str, any]:
        """
        验证主图质量
        
        返回:
        {
            "valid": bool,
            "issues": List[str],  # 发现的问题列表
            "confidence": float   # 0-1, 验证置信度
        }
        """
        issues = []
        
        try:
            # 解码图像
            img_bytes = base64.b64decode(image_b64)
            img = Image.open(io.BytesIO(img_bytes))
            img_array = np.array(img.convert('RGB'))
            
            # 1. 检查图像尺寸（应该是正方形）
            width, height = img.size
            if abs(width - height) > 50:  # 允许50px误差
                issues.append(f"图像不是正方形: {width}x{height}")
            
            # 2. 检查图像是否过暗或过亮
            brightness = np.mean(img_array)
            if brightness < 50:
                issues.append(f"图像过暗: 平均亮度 {brightness:.1f}")
            elif brightness > 230:
                issues.append(f"图像过亮: 平均亮度 {brightness:.1f}")
            
            # 3. 检查图像是否模糊（使用拉普拉斯方差）
            gray = np.mean(img_array, axis=2).astype(np.uint8)
            laplacian_var = _laplacian_variance(gray)
            if laplacian_var < 100:  # 阈值可调整
                issues.append(f"图像可能模糊: 清晰度 {laplacian_var:.1f}")
            
            # 4. 检查是否有大面积纯色（可能是生成失败）
            unique_colors = len(np.unique(img_array.reshape(-1, 3), axis=0))
            total_pixels = width * height
            color_diversity = unique_colors / total_pixels
            if color_diversity < 0.01:  # 颜色多样性太低
                issues.append(f"颜色多样性过低: {color_diversity:.4f}")
            
            confidence = 1.0 - (len(issues) * 0.2)  # 每个问题降低20%置信度
            
            return {
                "valid": len(issues) == 0,
                "issues": issues,
                "confidence": max(0.0, confidence),
                "metrics": {
                    "size": f"{width}x{height}",
                    "brightness": brightness,
                    "sharpness": laplacian_var,
                    "color_diversity": color_diversity,
                }
            }
            
        except Exception as e:
            return {
                "valid": False,
                "issues": [f"验证失败: {str(e)}"],
                "confidence": 0.0,
            }
    
    @staticmethod
    def validate_sku_scene(image_b64: str, expected_clothing_color: str = None) -> Dict[str, any]:
        """
        验证 SKU 场景图质量
        
        Args:
            image_b64: base64 编码的图像
            expected_clothing_color: 期望的服装主色调 (可选)
        """
        issues = []
        
        try:
            img_bytes = base64.b64decode(image_b64)
            img = Image.open(io.BytesIO(img_bytes))
            img_array = np.array(img.convert('RGB'))
            
            width, height = img.size
            
            # 1. 检查正方形
            if abs(width - height) > 50:
                issues.append(f"图像不是正方形: {width}x{height}")
            
            # 2. 检查底部区域（应该有脚/鞋子）
            bottom_region = img_array[-int(height*0.15):, :]  # 底部15%
            bottom_brightness = np.mean(bottom_region)
            
            # 如果底部太亮或太暗，可能没有脚
            if bottom_brightness > 240 or bottom_brightness < 20:
                issues.append(f"底部区域异常，可能缺少脚部: 亮度 {bottom_brightness:.1f}")
            
            # 3. 检查人物是否在画面中（中心区域应该有内容）
            center_region = img_array[
                int(height*0.3):int(height*0.7),
                int(width*0.3):int(width*0.7)
            ]
            center_variance = np.var(center_region)
            if center_variance < 100:
                issues.append(f"中心区域内容不足: 方差 {center_variance:.1f}")
            
            confidence = 1.0 - (len(issues) * 0.25)
            
            return {
                "valid": len(issues) == 0,
                "issues": issues,
                "confidence": max(0.0, confidence),
            }
            
        except Exception as e:
            return {
                "valid": False,
                "issues": [f"验证失败: {str(e)}"],
                "confidence": 0.0,
            }


def _laplacian_variance(gray_image: np.ndarray) -> float:
    """计算拉普拉斯方差（衡量图像清晰度）"""
    # 简化的拉普拉斯算子
    laplacian = np.array([[0, 1, 0], [1, -4, 1], [0, 1, 0]])
    
    # 卷积
    from scipy import signal
    try:
        filtered = signal.convolve2d(gray_image, laplacian, mode='valid')
        return float(np.var(filtered))
    except:
        # 如果 scipy 不可用，使用简化版本
        h, w = gray_image.shape
        variance_sum = 0
        count = 0
        for i in range(1, h-1):
            for j in range(1, w-1):
                lap = (4 * gray_image[i, j] - 
                       gray_image[i-1, j] - gray_image[i+1, j] -
                       gray_image[i, j-1] - gray_image[i, j+1])
                variance_sum += lap ** 2
                count += 1
        return variance_sum / count if count > 0 else 0
