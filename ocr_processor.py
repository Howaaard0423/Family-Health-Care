# ocr_processor.py
# 图片文字识别与资料类型匹配
# 如果 Tesseract 不在系统 PATH 中，需要手动指定路径

import os

from PIL import Image

try:
    import pytesseract
except ImportError:
    pytesseract = None
    print("警告: pytesseract 未安装，OCR 功能不可用。请执行: pip install pytesseract")

class OCRProcessor:
    """使用 OCR 识别图片中的文字，并根据关键词判断资料类型"""

    # 关键词映射表（可扩展）
    TYPE_KEYWORDS = {
        "血常规": ["白细胞", "血红蛋白", "红细胞", "血小板", "中性粒细胞", "淋巴细胞", "单核细胞", "嗜酸性粒细胞", "嗜碱性粒细胞", "血常规"],
        "CT": ["ct", "平扫", "增强", "层厚", "窗宽", "窗位", "重建", "螺旋ct"],
        "MRI": ["mri", "磁共振", "t1wi", "t2wi", "矢状位", "冠状位", "flair", "dwi", "mra"],
        "X线": ["x线", "x-ray", "dr", "cr", "胸片", "平片"],
        "入院记录": ["主诉", "现病史", "既往史", "入院记录", "入院日期", "体格检查"],
        "出院记录": ["出院记录", "出院诊断", "出院医嘱", "出院日期", "入院情况"],
        "超声": ["超声", "b超", "彩超", "多普勒", "回声", "探头"],
        "病理报告": ["病理", "活检", "免疫组化", "镜下所见", "病理诊断"],
        "心电图": ["心电图", "ecg", "心率", "pr间期", "qtc", "st段"]
    }

    @classmethod
    def recognize_type(cls, image_path):
        """识别图片，返回匹配的资料类型（如无法识别返回 None）"""
        if pytesseract is None:
            return None
        if not os.path.exists(image_path):
            return None
        try:
            # 打开图片并预处理（提高识别率）
            img = Image.open(image_path)
            # 缩放到合适大小（宽度不超过1500像素）
            if img.width > 1500:
                ratio = 1500 / img.width
                new_size = (1500, int(img.height * ratio))
                img = img.resize(new_size, Image.LANCZOS)
            # 转换为灰度图
            img = img.convert('L')
            # 使用 Tesseract 识别中文（chi_sim 简体中文）
            text = pytesseract.image_to_string(img, lang='chi_sim')
            text_lower = text.lower()
            # 匹配关键词，统计得分
            scores = {type_name: 0 for type_name in cls.TYPE_KEYWORDS}
            for type_name, keywords in cls.TYPE_KEYWORDS.items():
                for kw in keywords:
                    if kw.lower() in text_lower:
                        scores[type_name] += 1
            # 选择得分最高的类型
            if max(scores.values()) == 0:
                return None
            best_type = max(scores, key=scores.get)
            return best_type
        except Exception as e:
            print(f"OCR 识别失败: {e}")
            return None