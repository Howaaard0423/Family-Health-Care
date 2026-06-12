# file_info_utils.py
# 辅助函数：获取文件图标、大小、MIME类型

import os
import config

from PySide6.QtCore import QMimeDatabase

def get_file_icon_char(file_path):
    ext = os.path.splitext(file_path)[1].lower()
    icon_map = {
        '.pdf': '📄', '.doc': '📝', '.docx': '📝',
        '.xls': '📊', '.xlsx': '📊',
        '.ppt': '📽️', '.pptx': '📽️',
        '.txt': '📃', '.md': '📃',
        '.jpg': '🖼️', '.jpeg': '🖼️', '.png': '🖼️', '.bmp': '🖼️', '.gif': '🖼️',
        '.dcm': '🩻',
    }
    return icon_map.get(ext, '📁')

def get_file_size_str(file_path):
    size = os.path.getsize(file_path)
    for unit in config.SIZE_UNITS:
        if size < 1024.0:
            return f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size:.1f} GB"

def get_mime_type(file_path):
    mime = QMimeDatabase()
    return mime.mimeTypeForFile(file_path).name()

def is_image_file(file_path):
    ext = os.path.splitext(file_path)[1].lower()
    return ext in config.IMAGE_EXTS