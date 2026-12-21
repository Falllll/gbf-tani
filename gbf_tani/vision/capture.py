# gbf_tani/vision/capture.py
import cv2
import numpy as np
import pyautogui

from gbf_tani import context


def screenshot():
    """
    Screenshot (numpy array BGR).
    1 akun: layar penuh. Multi: cuma area jendela akun ini. Background: isi halaman lewat CDP.
    """
    browser = context.browser()
    if browser is not None:
        # --- background (CDP): mouse & layar asli tidak dipakai ---
        return browser.screenshot()

    region = context.region()
    if region is None:
        # --- 1 akun (perilaku lama, tidak diubah) ---
        img = pyautogui.screenshot()
    else:
        # --- multi akun ---
        with context.INPUT_LOCK:
            img = pyautogui.screenshot(region=region)
    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
