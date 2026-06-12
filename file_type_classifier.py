# file_type_classifier.py
# 根据文件扩展名返回资料类型、是否图片等

import os
import config

def classify_file(file_path):
    """返回 (doc_type, is_image)"""
    ext = os.path.splitext(file_path)[1].lower()
    if ext in config.IMAGE_EXTS:
        return None, True   # 图片类型需要 OCR 识别，返回 None 表示待识别
    doc_type = config.EXT_TO_DOC_TYPE.get(ext, config.DEFAULT_PRESET_TYPE)
    return doc_type, False

def get_doc_type_by_ext(ext):
    """根据扩展名直接获取资料类型（非图片）"""
    return config.EXT_TO_DOC_TYPE.get(ext, config.DEFAULT_PRESET_TYPE)