"""Đổi DOC cũ trong phiên Word riêng; mất bố cục nếu phải dùng antiword."""
import os
import sys
from io import BytesIO
from pathlib import Path
from shutil import which
from subprocess import DEVNULL, Popen, TimeoutExpired, run
from tempfile import TemporaryDirectory
from time import monotonic

from .content import UploadError, _word, editable_tabs
from .convert import Converted, _save, _text_blocks, rebuild


def verify_doc(raw):
    import olefile

    try:
        with olefile.OleFileIO(BytesIO(raw)) as compound:
            if not compound.exists('WordDocument'):
                raise UploadError('Tệp OLE không phải tài liệu Word .doc cũ.')
            if any(component.casefold() in {'vba', 'macros', 'objectpool', '_vba_project_cur'}
                   for entry in compound.listdir(storages=True) for component in entry):
                raise UploadError('Không hỗ trợ DOC chứa macro hoặc đối tượng nhúng.')
            fib = compound.openstream('WordDocument').read(12)
            if len(fib) < 12 or fib[:2] not in (b'\xec\xa5', b'\xdc\xa5'):
                raise UploadError('Không nhận dạng được nội dung Word .doc cũ.')
            if int.from_bytes(fib[10:12], 'little') & 0x8100:
                raise UploadError('Không hỗ trợ tài liệu Word .doc được mã hóa.')
    except OSError as exc:
        raise UploadError('Tệp Word .doc cũ không hợp lệ.') from exc


def _word_executable():
    import winreg

    for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        try:
            key = r'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\Winword.exe'
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key, 0, winreg.KEY_READ | view) as path:
                executable = Path(os.path.expandvars(winreg.QueryValue(path, None)).strip('"'))
                if executable.is_file():
                    return executable
        except OSError:
            continue
    raise FileNotFoundError('Không tìm thấy Word.')


def word_com(source, target):
    if sys.platform != 'win32':
        raise OSError('Word COM chỉ chạy trên Windows.')
    from subprocess import STARTF_USESHOWWINDOW, STARTUPINFO

    deadline = monotonic() + 60
    startup = STARTUPINFO(dwFlags=STARTF_USESHOWWINDOW, wShowWindow=0)
    # /w mở phiên riêng. Giữ handle do Popen trả về, không tìm/kill WINWORD theo tên.
    winword = Popen([str(_word_executable()), '/w', '/a', '/q'], startupinfo=startup,
                    stdin=DEVNULL, stdout=DEVNULL, stderr=DEVNULL)
    try:
        worker = Path(__file__).with_name('_word_worker.py')
        result = run([sys.executable, str(worker), str(winword.pid), str(source), str(target)],
                     timeout=max(0, deadline - monotonic()), stdin=DEVNULL, stdout=DEVNULL, stderr=DEVNULL,
                     check=False)
        if result.returncode or not target.is_file():
            raise OSError('Word COM không chuyển được DOC.')
        if target.stat().st_size > 60 * 1024**2:
            raise OSError('DOCX chuyển đổi quá lớn.')
        return target.read_bytes()
    finally:
        try:
            if winword.poll() is None:
                winword.kill()
        finally:
            winword.wait(timeout=2)


def antiword(source):
    tool = which('antiword')
    if tool is None and sys.platform == 'win32':
        git = Path(os.environ.get('ProgramFiles', r'C:\Program Files')) / 'Git/mingw64/bin/antiword.exe'
        if git.is_file():
            tool = str(git)
    if tool is None:
        raise FileNotFoundError('Không tìm thấy antiword.')
    result = run([tool, '-m', 'UTF-8.txt', '-w', '0', str(source)], capture_output=True,
                 timeout=12, check=False)
    if result.returncode or not result.stdout.strip() or len(result.stdout) > 320_000:
        raise OSError('Antiword không đọc được DOC.')
    return result.stdout.decode('utf-8')


def convert_doc(raw):
    verify_doc(raw)
    with TemporaryDirectory(prefix='lawvn-forms-') as temp:
        source, target = Path(temp) / 'source.doc', Path(temp) / 'converted.docx'
        source.write_bytes(raw)
        try:
            return Converted(_save(editable_tabs(_word(word_com(source, target)))), 'doc', 'word-com')
        except TimeoutExpired:
            warning = 'Word COM vượt 60 giây; antiword chỉ giữ chữ, không giữ bảng và bố cục.'
        except (OSError, UploadError):
            warning = 'Word COM không chuyển được; antiword chỉ giữ chữ, không giữ bảng và bố cục.'
        try:
            return Converted(rebuild([_text_blocks(antiword(source))]), 'doc', 'antiword', (warning,))
        except (OSError, TimeoutExpired, UnicodeError) as exc:
            raise UploadError('Không chuyển được DOC cũ bằng Word hoặc antiword; hãy lưu lại thành DOCX.', 422) from exc
