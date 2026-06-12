# hotkey_manager.py
# 快捷键管理器，支持保存和加载用户自定义的快捷键

import config

from PySide6.QtCore import QSettings
from PySide6.QtGui import QKeySequence

class HotkeyManager:
    def __init__(self):
        self.settings = QSettings(config.ORG_NAME, config.APP_NAME)

    def get_default_hotkeys(self):
        """返回默认快捷键映射（动作名 -> QKeySequence）"""
        return {
            "new_archive": QKeySequence("Ctrl+N"),
            "refresh_tree": QKeySequence("Ctrl+R"),
            "statistics": QKeySequence("Ctrl+S"),
            "backup": QKeySequence("Ctrl+B"),
            "restore": QKeySequence("Ctrl+Shift+R"),
            "archive_settings": QKeySequence("Ctrl+Shift+A"),
            "run_archive": QKeySequence("Ctrl+Shift+A"),
            "manage_archive": QKeySequence("Ctrl+Shift+M"),
            "repair": QKeySequence("Ctrl+Shift+D"),
            "blood_pressure": QKeySequence("Ctrl+Shift+B"),
            "blood_glucose": QKeySequence("Ctrl+Shift+G"),
            "search_focus": QKeySequence("Ctrl+F"),
            "exit": QKeySequence("Ctrl+Q"),
        }

    def get_hotkey(self, action_name):
        """获取指定动作的快捷键，若用户自定义过则返回自定义值，否则返回默认值"""
        default = self.get_default_hotkeys().get(action_name)
        if default is None:
            return None
        stored = self.settings.value(f"hotkey/{action_name}", default.toString(), type=str)
        return QKeySequence(stored)

    def set_hotkey(self, action_name, key_sequence):
        """保存用户自定义的快捷键"""
        self.settings.setValue(f"hotkey/{action_name}", key_sequence.toString())

    def reset_to_default(self, action_name):
        """重置为默认快捷键"""
        default = self.get_default_hotkeys().get(action_name)
        if default:
            self.settings.remove(f"hotkey/{action_name}")
            return default
        return None