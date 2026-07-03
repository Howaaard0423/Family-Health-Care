# 家庭病历档案 - 全病程归档平台

> 基于 PySide6 开发的，**完全本地化**的家庭病历档案平台，支持病历管理、DICOM序列、OCR识别、血压血糖记录等功能

---

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![PySide6](https://img.shields.io/badge/PySide6-6.6%2B-green.svg)](https://doc.qt.io/qtforpython-6/)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**本项目的代码99.9%由AI完成，如果这不符合你的理念，请见谅*

**本项目不会再更新，仅作为上交作业留档*

---

## 📋 功能特性

| 模块 | 功能描述 |
|------|---------|
| 📁 **病历管理** | 患者信息、就诊记录、资料文件管理 |
| 🩻 **DICOM序列** | 医学影像序列上传、预览、管理 |
| 🔍 **OCR识别** | 图片文字识别，自动分类资料类型 |
| 📊 **健康记录** | 血压、血糖数据记录与图表分析 |
| 🔒 **数据安全** | 加密备份与恢复功能 |
| 🎨 **主题切换** | 亮色/暗色主题、自定义背景 |
| ⌨️ **快捷键** | 支持自定义快捷键操作 |

---

## 📁 项目结构
```
家庭病历档案/
├── main.py                    # 主程序入口
├── config.py                  # 全局配置常量
├── archive_manager.py         # 归档管理器
├── backup_manager.py          # 备份管理器
├── batch_import_dialog.py     # 批量导入对话框
├── blood_pressure_widget.py   # 血压记录组件
├── blood_glucose_widget.py    # 血糖记录组件
├── dicom_handler.py           # DICOM处理模块
├── file_detail_widget.py      # 文件详情组件
├── file_type_classifier.py    # 文件类型分类器
├── hotkey_manager.py          # 快捷键管理器
├── ocr_processor.py           # OCR识别处理器
├── statistics_dialog.py       # 统计分析对话框
├── theme_manager.py           # 主题管理器
├── timeline_widget.py         # 时间线组件
├── visit_detail_widget.py     # 就诊详情组件
├── family_health.db           # SQLite数据库
├── uploads/                   # 上传文件存储目录
└── z_executeable_file.spec    # PyInstaller打包配置
```

---

## 🚀 快速开始

### 环境要求

- Python 3.10+
- PySide6 6.x
- 依赖库：pytesseract, pydicom, numpy, pillow, pyzipper, matplotlib

### 安装依赖

```bash
# 安装基础依赖
pip install pyside6 pytesseract pydicom numpy pillow pyzipper matplotlib wordcloud

# 如果需要Tesseract OCR支持（Windows）
# 下载并安装：https://github.com/UB-Mannheim/tesseract/wiki
```

### 运行程序

```bash
# 开发模式运行
python main.py
```

---

## 📦 打包说明

使用 PyInstaller 打包：

```bash
# 清理并重新打包
pyinstaller --clean z_executeable_file.spec

# 生成的exe位于 dist/ 目录下
```

打包后的文件结构：
```
dist/
└── Family_Health_Care_v1.0.exe    # 主程序
```

---

## 🔧 配置说明

### 全局配置 (`config.py`)

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `APP_NAME` | 应用名称 | 家庭病历档案 |
| `DB_FILENAME` | 数据库文件名 | family_health.db |
| `UPLOADS_DIR` | 上传文件目录 | uploads |
| `ARCHIVE_UPLOADS_DIR` | 归档文件目录 | archive_uploads |
| `DEFAULT_ARCHIVE_DAYS` | 默认归档天数 | 365 |

---

## 📱 使用说明

### 基本操作流程

1. **新建患者** → 输入患者姓名
2. **新建就诊** → 添加就诊记录（日期、诊断、医院）
3. **上传资料** → 支持图片、文档、DICOM序列
4. **查看详情** → 双击文件查看预览
5. **数据分析** → 查看血压/血糖统计图表

### 快捷键

| 快捷键 | 功能 |
|--------|------|
| `Ctrl+F` | 搜索患者/诊断 |
| `Ctrl+N` | 新建就诊 |
| `Ctrl+S` | 统计看板 |

---

## 🛡️ 数据安全

- **本地存储**: 所有数据存储在本地SQLite数据库
- **加密备份**: 支持密码加密的ZIP备份
- **自动归档**: 支持将旧就诊记录自动归档

---

## 📊 技术栈

| 分类 | 技术 | 版本 |
|------|------|------|
| GUI框架 | PySide6 | 6.x |
| 数据库 | SQLite3 | 内置 |
| OCR引擎 | Tesseract | 5.x |
| DICOM处理 | pydicom | 2.x |
| 图表绘制 | matplotlib | 3.x |

---

## 📝 更新日志

### v1.0 (2026-05)
- ✅ 支持病历管理、图片查看、主题切换
- ✅ 支持多文件拖拽上传，OCR识别文件类型
- ✅ 支持DICOM序列上传及预览
- ✅ 添加血压、血糖记录与统计功能
- ✅ 支持数据加密备份与恢复

---

## 📄 许可证

MIT License

---
***Take care of yourself, and be well.***