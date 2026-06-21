# dicom_handler.py
# DICOM 序列处理：读取头信息、复制文件夹、获取帧列表等

import os
import shutil
import pydicom
import numpy as np
from pathlib import Path

from pydicom.errors import InvalidDicomError
from PySide6.QtGui import QImage, QPixmap

def is_dicom_file(file_path):
    """快速判断文件是否为 DICOM 格式"""
    try:
        with open(file_path, 'rb') as f:
            header = f.read(128)
            if b'DICM' in header:
                return True
        ds = pydicom.dcmread(file_path, force=False, stop_before_pixels=True)
        return True
    except (InvalidDicomError, UnicodeDecodeError, OSError, AttributeError):
        return False

def get_series_info(folder_path):
    """扫描文件夹，找到第一个 DICOM 文件，提取序列信息
    返回: (SeriesInstanceUID, Modality, SeriesDescription, NumberOfFrames, 文件列表)
    """
    dcm_files = []
    for root, dirs, files in os.walk(folder_path):
        for f in files:
            full = os.path.join(root, f)
            if is_dicom_file(full):
                dcm_files.append(full)
    if not dcm_files:
        return None, None, None, 0, []
    ds = pydicom.dcmread(dcm_files[0], force=True, stop_before_pixels=True)
    series_uid = getattr(ds, 'SeriesInstanceUID', None)
    modality = getattr(ds, 'Modality', 'Unknown')
    series_desc = getattr(ds, 'SeriesDescription', '')
    number_of_frames = getattr(ds, 'NumberOfFrames', len(dcm_files))
    return series_uid, modality, series_desc, number_of_frames, dcm_files

def copy_series_folder(src_folder, target_base_dir, visit_id, patient_name, series_desc=""):
    """复制整个序列文件夹到目标目录，返回目标文件夹路径"""
    safe_desc = "".join(c for c in series_desc if c.isalnum() or c in '._-')[:50]
    if not safe_desc:
        safe_desc = "Series"
    target_dir = Path(target_base_dir) / f"{safe_desc}_{visit_id}"
    counter = 1
    while target_dir.exists():
        target_dir = Path(target_base_dir) / f"{safe_desc}_{visit_id}_{counter}"
        counter += 1
    shutil.copytree(src_folder, target_dir, dirs_exist_ok=False)
    return str(target_dir)

def get_frame_pixmap(file_path, frame_index=0):
    """从 DICOM 文件读取指定帧并转换为 QPixmap
    支持多帧文件和单帧文件，自动处理彩色到灰度的转换。
    返回 QPixmap 对象。
    """
    ds = pydicom.dcmread(file_path, force=True)
    # 获取像素数组
    try:
        pixel_array = ds.pixel_array
    except AttributeError:
        # 没有像素数据
        return QPixmap()

    # 处理多帧（pixel_array 可能是 (帧数, 高, 宽) 或 (帧数, 高, 宽, 通道)）
    if hasattr(ds, 'NumberOfFrames') and ds.NumberOfFrames > 1:
        if pixel_array.ndim >= 3:
            # 取指定帧
            if frame_index < pixel_array.shape[0]:
                pixel_array = pixel_array[frame_index]
            else:
                pixel_array = pixel_array[0]
        # 现在 pixel_array 可能是 2D 或 3D (带通道)
    else:
        # 单帧文件，直接使用 pixel_array（可能是 2D 或 3D）
        pass

    # 确保像素数组为 2D（灰度）。如果是 3D（宽/高/通道），取平均值转为灰度
    if pixel_array.ndim == 3:
        # 假设形状为 (height, width, channels) 或 (channels, height, width)
        if pixel_array.shape[0] in [3, 4] and pixel_array.shape[1] > 10:
            # 格式为 (channels, height, width) -> 转置为 (height, width, channels)
            pixel_array = np.transpose(pixel_array, (1, 2, 0))
        # 转换为灰度：取 RGB 的平均值
        if pixel_array.shape[-1] >= 3:
            pixel_array = np.mean(pixel_array, axis=-1).astype(pixel_array.dtype)
        else:
            # 单通道但形状为 (height, width, 1) -> 去除最后一维
            pixel_array = pixel_array.squeeze()
    elif pixel_array.ndim != 2:
        return QPixmap()

    # 归一化到 0-255
    if pixel_array.dtype != np.uint8:
        min_val = pixel_array.min()
        max_val = pixel_array.max()
        if max_val > min_val:
            pixel_array = (pixel_array - min_val) / (max_val - min_val) * 255
        else:
            pixel_array = np.zeros_like(pixel_array)
        pixel_array = pixel_array.astype(np.uint8)

    # 转换为 QImage 并返回 QPixmap
    height, width = pixel_array.shape
    bytes_per_line = width
    pixel_array = np.ascontiguousarray(pixel_array, dtype=np.uint8)
    qimg = QImage(pixel_array.data, width, height, bytes_per_line, QImage.Format_Grayscale8)
    return QPixmap.fromImage(qimg)