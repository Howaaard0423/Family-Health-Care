# config.py
# 全局常量配置

import sys
import os

# 应用程序基本信息
APP_NAME = "家庭病历档案"
ORG_NAME = "YourCompany"
DB_FILENAME = "family_health.db"
UPLOADS_DIR = "uploads"
ARCHIVE_UPLOADS_DIR = "archive_uploads"

# 文件类型相关
IMAGE_EXTS = {'.jpg', '.jpeg', '.png', '.bmp', '.gif'}
DOC_EXTS = {'.pdf', '.doc', '.docx', '.xls', '.xlsx', '.txt', '.md', '.ppt', '.pptx'}
SUPPORTED_EXTS = IMAGE_EXTS | DOC_EXTS

# 资料类型选项（用于对话框下拉框）
DOC_TYPE_OPTIONS = [
    "其他", "血常规", "CT", "MRI", "X线", "入院记录", "出院记录", "超声",
    "病理报告", "心电图", "PDF文档", "Word文档", "Excel表格", "演示文稿", "文本文件"
]
DICOM_MODALITY_OPTIONS = ["其他", "CT", "MRI", "X线", "超声", "PET", "SPECT"]
BATCH_TYPE_OPTIONS = DOC_TYPE_OPTIONS  # 批量导入相同

# 扩展名到资料类型的映射（用于非图片文件自动分类）
EXT_TO_DOC_TYPE = {
    '.pdf': "PDF文档",
    '.doc': "Word文档", '.docx': "Word文档",
    '.xls': "Excel表格", '.xlsx': "Excel表格",
    '.ppt': "演示文稿", '.pptx': "演示文稿",
    '.txt': "文本文件", '.md': "文本文件",
}

# 文件大小单位
SIZE_UNITS = ['B', 'KB', 'MB', 'GB']

# 默认值
DEFAULT_ARCHIVE_DAYS = 365
DEFAULT_PRESET_TYPE = "其他"
DEFAULT_HOSPITAL = "未知医院"
DEFAULT_DIAGNOSIS = "未知诊断"
DEFAULT_REMARK = "无"

# 主题相关（颜色可选项，但具体样式在 theme_manager 中）
THEME_NAMES = ["light", "dark", "blue"]

# 归档天数范围
ARCHIVE_DAYS_MIN = 30
ARCHIVE_DAYS_MAX = 3650

# 数据库索引名称
IDX_VISITS_PATIENT = "idx_visits_patient"
IDX_DOCS_VISIT = "idx_docs_visit"
IDX_VISITS_PATIENT_DATE = "idx_visits_patient_date"
IDX_DOCS_VISIT_SORT = "idx_documents_visit_sort"
IDX_DICOM_SERIES_VISIT_SORT = "idx_dicom_series_visit_sort"

# 默认字体（后备）
DEFAULT_FONT_FAMILY = "Segoe UI"
CUSTOM_FONT_FILENAME = "AlibabaHealthFont2.0CN-85B.ttf"

# 资源路径函数（已在主程序中定义，这里仅声明类型）
def resource_path(relative_path):
    """获取资源文件的绝对路径，兼容开发环境和 PyInstaller 打包"""
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.abspath("."), relative_path)
# 可在此扩展其他常量

# 文件选择过滤器
ALL_SUPPORTED_FILTER = f"所有支持的文件 ({' '.join('*' + ext for ext in SUPPORTED_EXTS)})"
IMAGE_FILTER = f"图片文件 ({' '.join('*' + ext for ext in IMAGE_EXTS)})"
DOC_FILTER = "文档文件 (*.pdf *.doc *.docx *.txt *.md)"
TABLE_FILTER = "表格文件 (*.xls *.xlsx)"
PRESENTATION_FILTER = "演示文稿 (*.ppt *.pptx)"
# 组合过滤器（用于多选）
ALL_FILES_COMBINED = f"{ALL_SUPPORTED_FILTER};;{IMAGE_FILTER};;{DOC_FILTER};;{TABLE_FILTER};;{PRESENTATION_FILTER}"