# hotkey_dialog.py
# 快捷键设置对话框

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QFormLayout, QDialogButtonBox, QKeySequenceEdit, QLabel, QMessageBox
)
from hotkey_manager import HotkeyManager

class HotkeyDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("自定义快捷键")
        self.setMinimumWidth(400)
        self.hotkey_manager = HotkeyManager()
        self.setup_ui()

    def setup_ui(self):
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.key_edits = {}
        actions = [
            ("new_archive", "新建档案"),
            ("refresh_tree", "刷新视图"),
            ("statistics", "统计看板"),
            ("backup", "备份数据"),
            ("restore", "恢复数据"),
            ("archive_settings", "归档设置"),
            ("run_archive", "立即归档"),
            ("manage_archive", "管理归档"),
            ("repair", "文件校验与修复"),
            ("blood_pressure", "血压跟踪"),
            ("blood_glucose", "血糖跟踪"),
            ("search_focus", "搜索框聚焦"),
            ("exit", "退出程序"),
        ]
        for action_name, display_name in actions:
            label = QLabel(display_name)
            edit = QKeySequenceEdit()
            edit.setKeySequence(self.hotkey_manager.get_hotkey(action_name))
            self.key_edits[action_name] = edit
            form.addRow(label, edit)

        layout.addLayout(form)

        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        button_box.accepted.connect(self.save_hotkeys)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)

    def save_hotkeys(self):
        for action_name, edit in self.key_edits.items():
            seq = edit.keySequence()
            if seq.isEmpty():
                # 如果为空，删除自定义，恢复默认
                self.hotkey_manager.settings.remove(f"hotkey/{action_name}")
            else:
                self.hotkey_manager.set_hotkey(action_name, seq)
        QMessageBox.information(self, "成功", "快捷键已保存，下次启动生效。")
        self.accept()