# password_dialog.py

import pyzipper

from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QLineEdit, QPushButton, QHBoxLayout, QMessageBox

class PasswordDialog(QDialog):
    def __init__(self, zip_path, parent=None):
        super().__init__(parent)
        self.zip_path = zip_path
        self.password = None
        self.setWindowTitle("恢复数据 - 密码验证")
        self.setModal(True)
        self.setup_ui()

    def setup_ui(self):
        layout = QVBoxLayout(self)

        label = QLabel("请输入备份密码：")
        layout.addWidget(label)

        self.error_label = QLabel("")
        self.error_label.setStyleSheet("color: red;")
        self.error_label.setVisible(False)
        layout.addWidget(self.error_label)

        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.Password)
        layout.addWidget(self.password_edit)

        btn_layout = QHBoxLayout()
        self.ok_btn = QPushButton("确定")
        self.cancel_btn = QPushButton("取消")
        btn_layout.addWidget(self.ok_btn)
        btn_layout.addWidget(self.cancel_btn)
        layout.addLayout(btn_layout)

        self.ok_btn.clicked.connect(self.on_ok)
        self.cancel_btn.clicked.connect(self.reject)

    def on_ok(self):
        pwd = self.password_edit.text()
        if not pwd:
            self.error_label.setText("密码不能为空")
            self.error_label.setVisible(True)
            return
        try:
            # 验证密码
            with pyzipper.AESZipFile(self.zip_path, 'r') as zf:
                zf.setpassword(pwd.encode('utf-8'))
                # 尝试读取文件列表，若密码错误会抛异常
                zf.namelist()
            self.password = pwd
            self.accept()
        except RuntimeError as e:
            if "password" in str(e).lower():
                self.error_label.setText("密码错误，请重新输入")
                self.error_label.setVisible(True)
                self.password_edit.clear()
            else:
                QMessageBox.critical(self, "错误", f"无法打开备份文件：{e}")
                self.reject()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"无法打开备份文件：{e}")
            self.reject()