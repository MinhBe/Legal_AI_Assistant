"""Gắn COM vào cửa sổ của đúng tiến trình Word do bộ đổi tạo ra."""
import sys
from time import sleep


def _attach(pid):
    from ctypes import (
        POINTER,
        WINFUNCTYPE,
        OleDLL,
        WinDLL,
        byref,
        c_void_p,
        create_unicode_buffer,
    )
    from ctypes.wintypes import BOOL, DWORD, HWND, LPARAM

    from comtypes.automation import IDispatch
    from comtypes.client import dynamic

    user32 = WinDLL('user32')
    callback = WINFUNCTYPE(BOOL, HWND, LPARAM)
    user32.EnumWindows.argtypes = (callback, LPARAM)
    user32.EnumChildWindows.argtypes = (HWND, callback, LPARAM)
    user32.GetClassNameW.argtypes = (HWND, c_void_p, DWORD)
    user32.GetWindowThreadProcessId.argtypes = (HWND, POINTER(DWORD))
    access = OleDLL('oleacc').AccessibleObjectFromWindow
    access.argtypes = (HWND, DWORD, c_void_p, c_void_p)

    def owned(hwnd):
        owner = DWORD()
        return user32.GetWindowThreadProcessId(hwnd, byref(owner)) and owner.value == pid
    candidates = []

    @callback
    def child(hwnd, _):
        name = create_unicode_buffer(32)
        if owned(hwnd) and user32.GetClassNameW(hwnd, name, len(name)) and name.value == '_WwG':
            candidates.append(hwnd)
        return True

    @callback
    def top(hwnd, _):
        if owned(hwnd):
            user32.EnumChildWindows(hwnd, child, 0)
        return True

    while True:  # Tiến trình cha áp hạn cứng cho cả bước chờ COM.
        candidates.clear()
        user32.EnumWindows(top, 0)
        for hwnd in candidates:
            pointer = POINTER(IDispatch)()
            try:
                access(hwnd, 0xFFFFFFF0, byref(IDispatch._iid_), byref(pointer))
                if pointer:
                    return dynamic.Dispatch(pointer).Application
            except OSError:
                continue
        sleep(.2)


def _convert(pid, source, target):
    app = _attach(pid)
    try:
        app.Visible = False
        app.DisplayAlerts = 0
        app.AutomationSecurity = 3  # msoAutomationSecurityForceDisable
        app.Options.UpdateLinksAtOpen = False
        doc = app.Documents.Open(FileName=source, ConfirmConversions=False, ReadOnly=True,
                                 AddToRecentFiles=False, Visible=False, NoEncodingDialog=True)
        try:
            doc.SaveAs2(FileName=target, FileFormat=12, AddToRecentFiles=False)
        finally:
            doc.Close(SaveChanges=0)
    finally:
        app.Quit(SaveChanges=0)


if __name__ == '__main__':
    _convert(int(sys.argv[1]), sys.argv[2], sys.argv[3])
