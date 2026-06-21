# backup_manager.py
# 数据备份与恢复管理器

import os
import shutil
import tempfile
import pyzipper
import config
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QThread, Signal

class BackupWorker(QThread):
    """备份线程"""
    progress = Signal(int, str)   # percentage, status
    finished = Signal(str)        # 备份文件路径
    error = Signal(str)           # 错误信息

    def __init__(self, db_path, uploads_path, save_path, password):
        super().__init__()
        self.db_path = db_path
        self.uploads_path = uploads_path
        self.save_path = save_path
        self.password = password

    def run(self):
        try:
            self.progress.emit(5, "准备备份数据...")
            # 创建临时目录
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            temp_dir = Path(tempfile.gettempdir()) / f"backup_{timestamp}"
            temp_dir.mkdir(parents=True, exist_ok=True)

            # 复制数据库文件
            shutil.copy2(self.db_path, temp_dir / config.DB_FILENAME)
            self.progress.emit(20, "已复制数据库文件")

            # 复制 uploads 文件夹
            if os.path.exists(self.uploads_path):
                dest_uploads = temp_dir / config.UPLOADS_DIR
                shutil.copytree(self.uploads_path, dest_uploads, dirs_exist_ok=True)
            self.progress.emit(50, f"已复制 {config.UPLOADS_DIR} 文件夹")

            # 创建加密 ZIP
            with pyzipper.AESZipFile(self.save_path, 'w', compression=pyzipper.ZIP_DEFLATED, encryption=pyzipper.WZ_AES) as zipf:
                zipf.setpassword(self.password.encode('utf-8'))
                # 添加文件
                for root, dirs, files in os.walk(temp_dir):
                    for file in files:
                        full_path = os.path.join(root, file)
                        arcname = os.path.relpath(full_path, temp_dir)
                        zipf.write(full_path, arcname)
                # 可选：添加注释
                comment = f"备份时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n数据库版本: 1.0"
                zipf.comment = comment.encode('utf-8')

            self.progress.emit(100, "备份完成")
            # 清理临时目录
            shutil.rmtree(temp_dir, ignore_errors=True)
            self.finished.emit(self.save_path)
        except Exception as e:
            self.error.emit(str(e))


class RestoreWorker(QThread):
    """恢复线程"""
    progress = Signal(int, str)
    finished = Signal()   # 恢复完成，提示重启
    error = Signal(str)

    def __init__(self, zip_path, target_dir, password):
        super().__init__()
        self.zip_path = zip_path
        self.target_dir = Path(target_dir)
        self.password = password

    def run(self):
        try:
            self.progress.emit(10, "正在解压备份文件...")
            # 创建临时解压目录
            temp_restore = Path(tempfile.gettempdir()) / "restore_temp"
            if temp_restore.exists():
                shutil.rmtree(temp_restore)
            temp_restore.mkdir(parents=True)

            # 解压加密 ZIP
            with pyzipper.AESZipFile(self.zip_path, 'r') as zipf:
                zipf.setpassword(self.password.encode('utf-8'))
                zipf.extractall(temp_restore)
            self.progress.emit(30, "解压完成，验证文件完整性...")

            # 检查必备文件
            db_file = temp_restore / config.DB_FILENAME
            uploads_dir = temp_restore / config.UPLOADS_DIR
            if not db_file.exists():
                self.error.emit(f"备份文件中缺少数据库文件 {config.DB_FILENAME}")
                return
            self.progress.emit(50, "文件完整性验证通过，正在替换数据...")

            # 备份当前数据（以防恢复失败）
            bak_db = self.target_dir / f"{config.DB_FILENAME}.bak"
            bak_uploads = self.target_dir / f"{config.UPLOADS_DIR}_old"
            restore_success = False

            # 如果备份已存在，先删除
            if bak_db.exists():
                os.remove(bak_db)
            if bak_uploads.exists():
                shutil.rmtree(bak_uploads, ignore_errors=True)

            # 备份当前数据
            shutil.copy2(self.target_dir / config.DB_FILENAME, bak_db)
            if (self.target_dir / config.UPLOADS_DIR).exists():
                shutil.move(self.target_dir / config.UPLOADS_DIR, bak_uploads)

            # 恢复数据库和 uploads
            try:
                shutil.copy2(db_file, self.target_dir / config.DB_FILENAME)
                # 替换 uploads
                if uploads_dir.exists():
                    if (self.target_dir / config.UPLOADS_DIR).exists():
                        shutil.rmtree(self.target_dir / config.UPLOADS_DIR, ignore_errors=True)
                    shutil.copytree(uploads_dir, self.target_dir / config.UPLOADS_DIR, dirs_exist_ok=True)
                restore_success = True
            except Exception as restore_error:
                # 恢复失败，回滚到原始状态
                if bak_uploads.exists():
                    if (self.target_dir / config.UPLOADS_DIR).exists():
                        shutil.rmtree(self.target_dir / config.UPLOADS_DIR, ignore_errors=True)
                    shutil.move(str(bak_uploads), str(self.target_dir / config.UPLOADS_DIR))
                if bak_db.exists():
                    shutil.copy2(bak_db, self.target_dir / config.DB_FILENAME)
                self.error.emit(f"恢复失败，已回滚: {str(restore_error)}")
                shutil.rmtree(temp_restore, ignore_errors=True)
                return

            self.progress.emit(90, "数据替换完成，正在清理...")

            # 清理临时目录
            shutil.rmtree(temp_restore, ignore_errors=True)
            # 清理备份目录
            if bak_uploads.exists():
                shutil.rmtree(bak_uploads, ignore_errors=True)
            if bak_db.exists():
                os.remove(bak_db)
            self.progress.emit(100, "恢复完成，请重启程序")
            self.finished.emit()
        except pyzipper.zipfile.BadZipFile:
            self.error.emit("ZIP 文件损坏")
        except RuntimeError as e:
            if "password" in str(e):
                self.error.emit("密码错误，请重新输入")
            else:
                self.error.emit(str(e))
        except Exception as e:
            self.error.emit(str(e))