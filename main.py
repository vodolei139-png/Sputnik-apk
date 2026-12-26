# -*- coding: utf-8 -*-
import os
import json
import time
import sys
import threading
import zipfile
import array


from kivy.app import App
def ensure_rec_dir():
    # 1) пробуем общедоступную папку
    pub = "/storage/emulated/0/Download/Sputnik"
    try:
        os.makedirs(pub, exist_ok=True)
        probe = os.path.join(pub, ".write_test")
        with open(probe, "w") as f:
            f.write("x")
        os.remove(probe)
        return pub
    except OSError:
        pass
    # 2) запасной вариант — приватная папка приложения, работает всегда
    priv = App.get_running_app().user_data_dir
    os.makedirs(priv, exist_ok=True)
    return priv
from kivy.clock import Clock
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.scrollview import ScrollView
from kivy.uix.popup import Popup
from kivy.core.window import Window
from kivy.graphics import (Color, Rectangle, PushMatrix, PopMatrix, Rotate,Translate)
from kivy.properties import StringProperty








FONT_REGULAR = 'fonts/Montserrat-Regular.ttf'
FONT_BOLD = 'fonts/Montserrat-Bold.ttf'
FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fonts')








CRASH_LOG_NAME = 'sputnik_crash.txt'








rec_dir = ensure_rec_dir()
tmp_path = os.path.join(rec_dir, "rec_tmp.m4a")








def _crash_paths():
    paths = []
    try:
        paths.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), CRASH_LOG_NAME))
    except Exception:
        pass
    try:
        paths.append('/sdcard/Download/Sputnik/' + CRASH_LOG_NAME)
    except Exception:
        pass
    return paths








def crash_write(tag, text):
    stamp = time.strftime('%Y-%m-%d %H:%M:%S')
    for p in _crash_paths():
        try:
            d = os.path.dirname(p)
            if d and not os.path.isdir(d):
                os.makedirs(d)
            with open(p, 'a', encoding='utf-8') as f:
                f.write('\n{} [{}] {}\n'.format(stamp, tag, text))
        except Exception:
            pass
def crash_tb(tag):
    try:
        import traceback
        crash_write(tag, traceback.format_exc())
    except Exception:
        pass








def _so_machine(path):
    """EM-код ELF-файла или None, если файл не ELF."""
    try:
        import struct
        with open(path, 'rb') as fh:
            head = fh.read(20)
        if len(head) < 20 or head[:4] != b'\x7fELF':
            return None
        return struct.unpack('<H', head[18:20])[0]
    except Exception:
        return None








def _quarantine_bad_sos():
    """Убирает .so-библиотеки чужой архитектуры (например, arm32 на arm64):
    они роняют импорт целиком. Питоновские модули работают и без них."""
    if not ANDROID:
        return
    mach = ''
    try:
        mach = (os.uname().machine or '').lower()
    except Exception:
        pass
    if 'aarch64' in mach or 'armv8' in mach:
        want = 183  # EM_AARCH64
    elif 'armv7' in mach or 'armv6' in mach:
        want = 40   # EM_ARM
    else:
        return
    roots = []
    try:
        import sysconfig
        p = sysconfig.get_paths().get('purelib')
        if p:
            roots.append(p)
    except Exception:
        pass
    try:
        roots.append(os.path.join(
            os.path.dirname(os.path.dirname(os.__file__)), 'site-packages'))
    except Exception:
        pass
    removed = 0
    seen = set()
    for root in roots:
        if not root or root in seen or not os.path.isdir(root):
            continue
        seen.add(root)
        for dirpath, dirnames, filenames in os.walk(root):
            for fn in filenames:
                if not fn.endswith('.so'):
                    continue
                p = os.path.join(dirpath, fn)
                if p in seen:
                    continue
                seen.add(p)
                em = _so_machine(p)
                if em is None or em == want:
                    continue
                try:
                    os.remove(p)
                    removed += 1
                except Exception:
                    try:
                        os.rename(p, p + '.badabi')
                        removed += 1
                    except Exception:
                        pass
    if removed:
        crash_write('BOOT', 'quarantined {} wrong-ABI .so files'.format(removed))








# ============================================================
# Мини-PDF на чистом Python: без fpdf2, fonttools, pillow.
# Кириллица — через встроенный TTF-шрифт (Identity-H).
# ============================================================
import struct as _struct








PAGE_W = 595.28
PAGE_H = 841.89
MARGIN = 40.0








class Ttf(object):
    """Минимальный разбор TTF: cmap (fmt 4/12), hmtx, head, hhea."""
    def __init__(self, data):
        self.data = data
        self.ok = False
        self._cmap = {}
        self._widths = {}
        self._default_w = 500
        self.upem = 1000
        self.asc = 800
        self.desc = -200
        try:
            num = _struct.unpack('>H', data[4:6])[0]
            tables = {}
            for i in range(num):
                off = 12 + i * 16
                tag = data[off:off + 4]
                t_off, t_len = _struct.unpack('>II', data[off + 8:off + 16])
                tables[tag] = (t_off, t_len)
            if not (b'cmap' in tables and b'hmtx' in tables
                    and b'head' in tables and b'hhea' in tables):
                return
            self._parse_cmap(tables[b'cmap'])
            h_off = tables[b'hhea'][0]
            self.num_hmetrics = _struct.unpack(
                '>H', data[h_off + 34:h_off + 36])[0] or 1
            self.asc = int(round(_struct.unpack(
                '>h', data[h_off + 4:h_off + 6])[0] * 1000.0 / self.upem))
            self.desc = int(round(_struct.unpack(
                '>h', data[h_off + 6:h_off + 8])[0] * 1000.0 / self.upem))
            m_off = tables[b'hmtx'][0]
            last = 0
            for g in range(min(self.num_hmetrics, 8192)):
                last = _struct.unpack(
                    '>H', data[m_off + g * 4:m_off + g * 4 + 2])[0]
                self._widths[g] = last
            self._default_w = last or 500
            self._head_off = tables[b'head'][0]
            self.ok = True
        except Exception:
            self.ok = False








    def _parse_cmap(self, cmap):
        c_off = cmap[0]
        n = _struct.unpack('>H', self.data[c_off + 2:c_off + 4])[0]
        best = None
        for i in range(n):
            rec = c_off + 4 + i * 8
            pid, eid, off = _struct.unpack('>HHI', self.data[rec:rec + 8])
            sub = c_off + off
            fmt = _struct.unpack('>H', self.data[sub:sub + 2])[0]
            score = 2 if fmt == 12 else (1 if fmt == 4 else 0)
            if best is None or score > best[0]:
                best = (score, sub, fmt)
        if not best or best[0] == 0:
            return
        sub, fmt = best[1], best[2]
        if fmt == 4:
            segx2 = _struct.unpack('>H', self.data[sub + 6:sub + 8])[0]
            seg = segx2 // 2
            end_off = sub + 14
            start_off = end_off + segx2 + 2
            delta_off = start_off + segx2
            range_off = delta_off + segx2
            for s in range(seg):
                end = _struct.unpack(
                    '>H', self.data[end_off + s * 2:end_off + s * 2 + 2])[0]
                start = _struct.unpack(
                    '>H', self.data[start_off + s * 2:start_off + s * 2 + 2])[0]
                delta = _struct.unpack(
                    '>h', self.data[delta_off + s * 2:delta_off + s * 2 + 2])[0]
                ro = _struct.unpack(
                    '>H', self.data[range_off + s * 2:range_off + s * 2 + 2])[0]
                if ro == 0:
                    for c in range(start, min(end, 0xFFFF) + 1):
                        if c != 0xFFFF:
                            self._cmap[c] = (c + delta) & 0xFFFF
                else:
                    for c in range(start, min(end, 0xFFFF) + 1):
                        if c == 0xFFFF:
                            continue
                        gi_off = range_off + s * 2 + ro + (c - start) * 2
                        gi = _struct.unpack(
                            '>H', self.data[gi_off:gi_off + 2])[0]
                        if gi:
                            gi = (gi + delta) & 0xFFFF
                        self._cmap[c] = gi
        elif fmt == 12:
            n_groups = _struct.unpack('>I', self.data[sub + 12:sub + 16])[0]
            g_off = sub + 16
            for g in range(n_groups):
                go = g_off + g * 12
                s, e, gi = _struct.unpack('>III', self.data[go:go + 12])
                for c in range(s, e + 1):
                    self._cmap[c] = gi + (c - s)








    def units_per_em(self):
        return _struct.unpack(
            '>H', self.data[self._head_off + 18:self._head_off + 20])[0] or 1000








    def gid(self, ch):
        return self._cmap.get(ord(ch), 0)








    def width(self, ch, size):
        w = self._widths.get(self.gid(ch), self._default_w)
        return w * size / float(self.upem)
















def _n(v):
    s = ('%.2f' % float(v)).rstrip('0').rstrip('.')
    return s if s else '0'








class SimplePdf(object):
    def __init__(self, reg, bold):
        self.reg = reg if reg and reg.ok else None
        self.bold = bold if bold and bold.ok else None
        self.pages = []
        self.cur = []
        self.used = {'reg': set(), 'bold': set()}
        self.y = PAGE_H - MARGIN
































































































































    def _page_break(self):
        if self.cur:
            self.pages.append(self.cur)
        self.cur = []
        self.y = PAGE_H - MARGIN
































































































































    def _wrap(self, text, font, size):
        maxw = PAGE_W - 2 * MARGIN
        lines = []
        for para in str(text).split('\n'):
            words = para.split(' ')
            line = ''
            for w in words:
                cand = w if not line else line + ' ' + w
                if sum(font.width(ch, size) for ch in cand) <= maxw:
                    line = cand
                    continue
                if line:
                    lines.append(line)
                    line = ''
                while sum(font.width(ch, size) for ch in w) > maxw:
                    cut = 1
                    while cut < len(w) and sum(
                            font.width(ch, size) for ch in w[:cut + 1]) <= maxw:
                        cut += 1
                    lines.append(w[:cut])
                    w = w[cut:]
                line = w
            lines.append(line)
        return lines
































































































































    def _put(self, s, size, key):
        font = self.bold if key == 'bold' else self.reg
        if font is None:
            return
        for ln in self._wrap(s, font, size):
            if self.y < MARGIN + size:
                self._page_break()
            self.used[key].update(ln)
            hexs = ''.join('%04X' % font.gid(ch) for ch in ln)
            self.cur.append((key, size, MARGIN, self.y, hexs))
            self.y -= size * 1.35
































































































































    def head(self, s, size):
        self._put(s, size, 'bold')
































































































































    def body(self, s, size):
        self._put(s, size, 'reg')
































































































    def build(self):
        if self.reg is None:
            return None
        self._page_break()
        objs = {}
        order = []
































































































































        def add(body):
            n = len(order) + 1
            order.append(body)
            return n
































































































































        content_ids = []
        for items in self.pages:
            parts = []
            for key, size, x, y, hexs in items:
                fnum = 2 if key == 'bold' else 1
                parts.append('BT /F%d %s Tf %s %s Td <%s> Tj ET' % (
                    fnum, _n(size), _n(x), _n(y), hexs))
            stream = '\n'.join(parts)
            content_ids.append(add(
                '<< /Length %d >>\nstream\n%s\nendstream' % (
                    len(stream), stream)))
        font_ids = {}
        for key, fnum, ttf in (('reg', 1, self.reg), ('bold', 2, self.bold)):
            if ttf is None:
                font_ids[key] = None
                continue
            glyphs = sorted(set([0]) |
                            set(ttf.gid(c) for c in self.used[key]))
            w_list = [ttf._widths.get(g, ttf._default_w) for g in glyphs]
            ff = add('<< /Length %d /Length1 %d >>\nstream\n' % (
                len(ttf.data), len(ttf.data)) + ttf.data.decode('latin-1')
                + '\nendstream')
            fd = add('<< /Type /FontDescriptor /FontName /SputnikFont /Flags 32 '
                     '/FontBBox [0 %d %d %d] /ItalicAngle 0 /Ascent %d /Descent %d '
                     '/CapHeight %d /StemV 80 /FontFile2 %d 0 R >>' % (
                         ttf.desc, ttf.upem, ttf.asc, ttf.asc, ttf.desc,
                         max(600, ttf.asc // 2), ff))
            desc = add('<< /Type /Font /Subtype /CIDFontType2 /BaseFont /SputnikFont '
                       '/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) '
                       '/Supplement 0 >> /FontDescriptor %d 0 R /DW %d /W [0 [%s]] '
                       '/CIDToGIDMap /Identity >>' % (
                           fd, ttf.units_per_em(),
                           ' '.join(str(w) for w in w_list)))
            pairs = sorted(set([(0, 32)] +
                               [(ttf.gid(c), ord(c)) for c in self.used[key]]))
            chunks = []
            for i in range(0, len(pairs), 100):
                part = pairs[i:i + 100]
                rows = '\n'.join('<%04X> <%04X>' % (g, u) for g, u in part)
                chunks.append('%d beginbfchar\n%s\nendbfchar' % (
                    len(part), rows))
            tu_body = ('/CIDInit /ProcSet findresource begin\n12 dict begin\n'
                       'begincmap\n/CIDSystemInfo << /Registry (Adobe) '
                       '/Ordering (UCS) /Supplement 0 >> def\n'
                       '/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n'
                       '1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n'
                       + '\n'.join(chunks) +
                       '\nendcmap\nCMapName currentdict /CMap defineresource pop\n'
                       'end\nend')
            tu = add('<< /Length %d >>\nstream\n%s\nendstream' % (
                len(tu_body), tu_body))
            font_ids[key] = add(
                '<< /Type /Font /Subtype /Type0 /BaseFont /SputnikFont '
                '/Encoding /Identity-H /DescendantFonts [%d 0 R] '
                '/ToUnicode %d 0 R >>' % (desc, tu))
        pages_id = add('')
        page_ids = []
        for cid in content_ids:
            f1 = font_ids['reg'] or 0
            f2 = font_ids['bold'] or f1
            pid = add('<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %s %s] '
                      '/Resources << /Font << /F1 %d 0 R /F2 %d 0 R >> >> '
                      '/Contents %d 0 R >>' % (
                          pages_id, _n(PAGE_W), _n(PAGE_H), f1, f2, cid))
            page_ids.append(pid)
        objs[pages_id] = ('<< /Type /Pages /Kids [%s] /Count %d >>' % (
            ' '.join('%d 0 R' % p for p in page_ids), len(page_ids)))
        order[pages_id - 1] = objs[pages_id]
        catalog = add('<< /Type /Catalog /Pages %d 0 R >>' % pages_id)
        out = bytearray(b'%PDF-1.7\n%\xe2\xe3\xcf\xd3\n')
        offsets = {}
        for i, body in enumerate(order):
            n = i + 1
            offsets[n] = len(out)
            out += b'%d 0 obj\n' % n
            if isinstance(body, str):
                out += body.encode('latin-1')
            else:
                out += body
            out += b'\nendobj\n'
        xref_pos = len(out)
        out += b'xref\n0 %d\n' % (len(order) + 1)
        out += b'0000000000 65535 f \n'
        for i in range(len(order)):
            out += ('%010d 00000 n \n' % offsets[i + 1]).encode('latin-1')
        out += ('trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n'
                % (len(order) + 1, catalog, xref_pos)).encode('latin-1')
        return bytes(out)
































































































































































































































































def mini_build_pdf(notes, app_version, font_dir):
    """Собирает PDF заметок. Возвращает (bytes, note) — note для статуса."""
    import os as _os
    reg = bold = None
    used_font = ''
    for name, attr in (('Montserrat-Regular.ttf', 'reg'),
                       ('Montserrat-Bold.ttf', 'bold')):
        path = _os.path.join(font_dir, name)
        try:
            with open(path, 'rb') as f:
                ttf = Ttf(f.read())
            if ttf.ok:
                if attr == 'reg':
                    reg = ttf
                else:
                    bold = ttf
                used_font = used_font or name
        except Exception:
            pass
    if bold is None:
        bold = reg
    if reg is None:
        return None, 'шрифт fonts/Montserrat-Regular.ttf не найден или не читается'
    try:
        doc = SimplePdf(reg, bold)
        doc.head('Sputnik - заметки (v' + app_version + ')', 15)
        doc.body('Экспорт: ' + time.strftime('%d.%m.%Y %H:%M'), 10)
        doc.body('Заметок: ' + str(len(notes)) + ' (шрифт: ' +
                 (used_font or 'нет') + ')', 10)
        for i, note in enumerate(notes):
            tag = note.get('tag') or 'Без темы'
            if len(notes) > 1:
                doc.head('Заметка ' + str(i + 1) + ' - ' + tag, 12)
            else:
                doc.head(tag, 12)
            doc.body('Дата: ' + note.get('date', ''), 10)
            doc.body(note.get('text') or '(без текста)', 11)
            if note.get('filename'):
                doc.body('Аудио: ' + note.get('filename'), 9)
        data = doc.build()
        if data is None:
            return None, 'внутренняя ошибка сборки PDF'
        return data, ''
    except Exception as e:
        return None, str(e)[:160]




crash_log_boot = crash_write('BOOT', 'imports kivy ok')
from kivy.base import ExceptionHandler, ExceptionManager




class _KivyCrashHandler(ExceptionHandler):
    def handle_exception(self, inst):
        try:
            crash_write('KIVY', repr(inst)[:500])
        except Exception:
            pass
        return ExceptionManager.PASS




ExceptionManager.add_handler(_KivyCrashHandler())




ANDROID = False
ANDROID_ERR = ''
try:
    from jnius import autoclass, cast, PythonJavaClass, java_method
    from android.permissions import request_permissions, Permission
    ANDROID = True
    MediaRecorder = autoclass('android.media.MediaRecorder')
    try:
        AudioSource = autoclass('android.media.MediaRecorder$AudioSource')
    except Exception:
        AudioSource = None
    try:
        OutputFormat = autoclass('android.media.MediaRecorder$OutputFormat')
    except Exception:
        class _OutputFormatCls(object):
            MPEG_4 = 2
            THREE_GPP = 1
            DEFAULT = 0
        OutputFormat = _OutputFormatCls
    try:
        AudioEncoder = autoclass('android.media.MediaRecorder$AudioEncoder')
    except Exception:
        class _AudioEncoderCls(object):
            AAC = 3
            AMR_NB = 1
            DEFAULT = 0
        AudioEncoder = _AudioEncoderCls
    try:
        ContentValues = autoclass('android.content.ContentValues')
    except Exception:
        ContentValues = None
    try:
        MediaStoreAudioMedia = autoclass(
            'android.provider.MediaStoreMedia')
    except Exception:
        MediaStoreAudioMedia = None
    try:
        MediaStoreDownloads = autoclass(
            'android.provider.MediaStore$Downloads')
    except Exception:
        MediaStoreDownloads = None
    try:
        Environment = autoclass('android.os.Environment')
    except Exception:
        Environment = None




    MediaPlayer = autoclass('android.media.MediaPlayer')
    IntentCls = autoclass('android.content.Intent')
    ClipDataCls = autoclass('android.content.ClipData')
    StringCls = autoclass('java.lang.String')
    ArrayListCls = autoclass('java.util.ArrayList')
    UriCls = autoclass('android.net.Uri')
    FileCls = autoclass('java.io.File')
    PythonActivity = autoclass('org.kivy.android.PythonActivity')
    AudioRecordCls = autoclass('android.media.AudioRecord')
    AudioFormatCls = autoclass('android.media.AudioFormat')
    BuildVersion = autoclass('android.os.Build$VERSION')
    class AccelListener(PythonJavaClass):
        """Слушатель акселерометра: пишет наклон в приложение."""
        __javainterfaces__ = ['android/hardware/SensorEventListener']
        def __init__(self, app):
            super(AccelListener, self).__init__()
            self.app = app
            self.app.ax = 0.0
            self.app.ay = 0.0




        @java_method('(Landroid/hardware/Sensor;I)V')
        def onAccuracyChanged(self, sensor, accuracy):
            pass




        @java_method('(Landroid/hardware/SensorEvent;)V')
        def onSensorChanged(self, event):
            try:
                values = event.values
                self.app.ax = float(values[0])
                self.app.ay = float(values[1])
            except Exception:
                pass
except Exception as e:
    ANDROID = False
    ANDROID_ERR = str(e)
crash_write('BOOT', 'android block done, ANDROID={}'.format(ANDROID))


def fix_thread_classloader():
    """Фоновые Python-потоки создаются без Java-контекста: их загрузчик
    классов пуст (DexPathList[[directory ""]]), и классы из APK для них
    невидимы. Назначаем потоку загрузчик активити — org.vosk.* становятся
    доступны. Вызывать первой строкой в каждом фоновом потоке."""
    if not ANDROID:
        return
    try:
        Thread = autoclass('java.lang.Thread')
        act = autoclass('org.kivy.android.PythonActivity')
        Thread.currentThread().setContextClassLoader(
            act.mActivity.getClassLoader())
    except Exception as e:
        crash_write('CL', 'classloader fix failed: ' + str(e)[:300])




RECORD_DIR = 'Music/Sputnik'
EXPORT_DIR = 'Download/Sputnik'
NOTES_FILE = 'notes.json'
NOTES_BAK = 'notes_backup.json'
APP_VERSION = '1.12.19'




LONG_TAP_SEC = 0.8
DEFAULT_TAG = 'Без темы'




TAG_COLORS = [
    (0.4, 0.7, 1.0, 1),
    (0.5, 0.9, 0.6, 1),
    (1.0, 0.75, 0.5, 1),
    (0.9, 0.6, 1.0, 1),
    (1.0, 0.6, 0.7, 1),
    (0.7, 0.9, 0.95, 1),
]
def tag_color(tag):
    try:
        idx = sum(ord(c) for c in str(tag)) % len(TAG_COLORS)
    except Exception:
        idx = 0
    return TAG_COLORS[idx]




def all_tags(notes):
    tags = []
    for n in notes:
        t = n.get('tag') or DEFAULT_TAG
        if t not in tags:
            tags.append(t)
    return tags








def with_bg(widget, rgba):
    with widget.canvas.before:
        widget._bg = Color(*rgba)
        widget._bg_rect = Rectangle(pos=widget.pos, size=widget.size)




    def _sync(instance, value):
        widget._bg_rect.pos = widget.pos
        widget._bg_rect.size = widget.size
    widget.bind(pos=_sync, size=_sync)
    return widget
def with_translate(widget):
    """Позволяет сдвигать виджет целиком, меняя widget._trans.x/y."""
    try:
        with widget.canvas.before:
            PushMatrix()
            widget._trans = Translate()
        with widget.canvas.after:
            PopMatrix()
    except Exception as e:
        print('with_translate failed:', e)
    return widget
class RaiseButton(Button):
    """Кнопка с выпуклостью. База — штатная заливка Kivy с подкраской,
    объёмные кромки рисуются поверх и защищены."""
    def __init__(self, base=(0.5, 0.5, 0.5, 1), **kwargs):
        self.base_color = tuple(base)
        kwargs.setdefault('background_color', tuple(base))
        super(RaiseButton, self).__init__(**kwargs)
        try:
            with self.canvas.after:
                self._col_a = Color(1, 1, 1, 0.22)
                self._rect_a = Rectangle()
                self._col_b = Color(0, 0, 0, 0.3)
                self._rect_b = Rectangle()
            self.bind(pos=self._redraw, size=self._redraw, state=self._redraw)
            Clock.schedule_once(self._redraw, 0)
        except Exception as e:
            print('RaiseButton init failed:', e)
    def set_base(self, color):
        self.base_color = tuple(color)
        try:
            self.background_color = self.base_color
            self._redraw()
        except Exception as e:
            print('RaiseButton set_base failed:', e)
    def _redraw(self, *args):
        try:
            pressed = (self.state == 'down')
            if pressed:
                self.background_color = (
                    self.base_color[0] * 0.7,
                    self.base_color[1] * 0.7,
                    self.base_color[2] * 0.7,
                    1)
            else:
                self.background_color = self.base_color
            strip = max(2.0, self.height * 0.12)
            if pressed:
                self._col_a.rgba = (0, 0, 0, 0.35)
                self._rect_a.pos = (self.x, self.y + self.height - strip)
                self._rect_a.size = (self.width, strip)
                self._col_b.rgba = (1, 1, 1, 0.18)
                self._rect_b.pos = (self.x, self.y)
                self._rect_b.size = (self.width, strip)
            else:
                self._col_a.rgba = (1, 1, 1, 0.22)
                self._rect_a.pos = (self.x, self.y + self.height - strip)
                self._rect_a.size = (self.width, strip)
                self._col_b.rgba = (0, 0, 0, 0.3)
                self._rect_b.pos = (self.x, self.y)
                self._rect_b.size = (self.width, strip)
        except Exception as e:
            print('RaiseButton redraw failed:', e)
class WatermarkLabel(Label):
    def __init__(self, angle=-30, **kwargs):
        super(WatermarkLabel, self).__init__(**kwargs)
        self._angle = angle
        with self.canvas.before:
            PushMatrix()
            self._rot = Rotate()
        with self.canvas.after:




           PopMatrix()
        self.bind(pos=self._sync_rot, size=self._sync_rot)




    def _sync_rot(self, *args):
        self._rot.origin = self.center
        self._rot.axis = (0, 0, 1)
        self._rot.angle = self._angle








class LongTapArea(BoxLayout):
    """Контейнер, который срабатывает при удержании пальца LONG_TAP_SEC секунд.
    Перемещение пальца (скролл списка) и отпускание отменяют срабатывание.
    Событие не перехватывает — вложенные кнопки продолжают работать."""
    def __init__(self, on_long_tap, **kwargs):
        super(LongTapArea, self).__init__(**kwargs)
        self._cb = on_long_tap
        self._ev = None
        try:
            self.bind(on_touch_down=self._on_down,
                      on_touch_move=self._on_cancel,
                      on_touch_up=self._on_cancel)
        except Exception as e:
            print('LongTapArea init failed:', e)








    def _on_down(self, inst, touch):
        try:
            if self._ev is None and self.collide_point(*touch.pos):
                self._ev = Clock.schedule_once(self._fire, LONG_TAP_SEC)
        except Exception as e:




           print('LongTapArea down failed:', e)
        return False
    def _on_cancel(self, *args):
        if self._ev:
            self._ev.cancel()
            self._ev = None
    def _fire(self, dt):
        self._ev = None
        try:
            self._cb()
        except Exception as e:
            print('long tap failed:', e)
class WrapLabel(Label):
    def __init__(self, on_layout_change=None, **kwargs):
        super(WrapLabel, self).__init__(**kwargs)
        self._on_layout_change = on_layout_change
        self.size_hint_y = None
        self.halign = 'left'
        self.valign = 'top'
        self.bind(width=self._upd, texture_size=self._upd)
        Clock.schedule_once(self._upd, 0)
    def _upd(self, *args):
        if not self.width or self.width <= 0:
            return
        self.text_size = (self.width, None)
        self.height = self.texture_size[1]
        if self._on_layout_change:
            self._on_layout_change(self.texture_size[1])
def fmt_mmss(total_ms):
    total_sec = int(total_ms // 1000)
    return '{:d}:{:02d}'.format(total_sec // 60, total_sec % 60)
class NoteItem(BoxLayout):
    PALETTE = [
        (1.0, 0.97, 0.6, 1),
        (0.6, 0.93, 0.87, 1),
        (1.0, 0.68, 0.6, 1),
    ]
    def __init__(self, note, index, on_play, on_share, on_pdf, on_delete,
                 on_edit, on_transcribe, **kwargs):
        super(NoteItem, self).__init__(**kwargs)
        self.note = note
        self._armed = False
        self.orientation = 'horizontal'
        self.spacing = 4
        self.padding = (6, 5, 6, 5)
        self.size_hint_y = None
        self.height = 132
        with_bg(self, self.PALETTE[index % len(self.PALETTE)])
        tag = note.get('tag') or DEFAULT_TAG
        left = LongTapArea(
            on_long_tap=lambda: on_edit(self.note),
            orientation='vertical',
            size_hint_x=0.48,
            spacing=2,
        )
        badge = with_bg(Label(
            text=' ' + tag + ' ',
            font_name=FONT_REGULAR,
            font_size='10sp',
            color=(0.1, 0.1, 0.1, 1),
            size_hint=(None, None),
            height=18,
        ), tag_color(tag))
        def _fit_badge(inst, *a):
            inst.width = max(40, inst.texture_size[0] + 8)
        badge.bind(texture_size=_fit_badge)
        tag_row = BoxLayout(orientation='horizontal', size_hint_y=None, height=20)
        tag_row.add_widget(badge)
        tag_row.add_widget(Label(size_hint_x=1))
        left.add_widget(tag_row)
        left.add_widget(Label(
            text=note.get('date', ''),
            font_name=FONT_BOLD,
            color=(0.1, 0.1, 0.1, 1),
            font_size='13sp',
            size_hint_y=None,
            height=22,
        ))
        def _relayout(text_height):
            new_h = max(132, 20 + 2 + 22 + 2 + int(text_height) + 42)
            if new_h != self.height:
                self.height = new_h
        lbl_text = WrapLabel(
            text=note.get('text') or '(без текста)',
            font_name=FONT_REGULAR,
            color=(0.15, 0.15, 0.15, 1),
            font_size='12sp',
            on_layout_change=_relayout,
        )
        left.add_widget(lbl_text)
        self.add_widget(left)
        right = BoxLayout(orientation='vertical', size_hint_x=0.52, spacing=3)
        row1 = BoxLayout(orientation='horizontal', spacing=3)
        row2 = BoxLayout(orientation='horizontal', spacing=3)
        right.add_widget(row1)
        right.add_widget(row2)
        btn_play = RaiseButton(
            text='СЛУШАТЬ',
            font_name=FONT_REGULAR,
            font_size='9sp',
            base=(0.12, 0.45, 0.85, 1),
        )
        btn_play.bind(on_release=lambda *a: on_play(self.note))
        btn_share = RaiseButton(
            text='ОТПРАВИТЬ',
            font_name=FONT_REGULAR,
            font_size='9sp',
            base=(0.95, 0.55, 0.05, 1),
        )
        btn_share.bind(on_release=lambda *a: on_share(self.note))
        btn_pdf = RaiseButton(
            text='PDF',
            font_name=FONT_REGULAR,
            font_size='9sp',
            base=(0.25, 0.5, 0.6, 1),
        )
        btn_pdf.bind(on_release=lambda *a: on_pdf(self.note))
        self.btn_delete = RaiseButton(
            text='УДАЛИТЬ',
            font_name=FONT_REGULAR,
            font_size='9sp',
            base=(0.7, 0.15, 0.15, 1),
        )
        self.btn_delete.bind(on_release=lambda *a: self._delete_tap(on_delete))
        row1.add_widget(btn_play)
        row1.add_widget(btn_share)
        row2.add_widget(btn_pdf)
        row2.add_widget(self.btn_delete)
        row3 = BoxLayout(orientation='horizontal', spacing=3)
        btn_trans = RaiseButton(
            text='РАСШИФРОВАТЬ',
            font_name=FONT_REGULAR,
            font_size='9sp',
            base=(0.55, 0.3, 0.75, 1),
        )
        btn_trans.bind(on_release=lambda *a: on_transcribe(self.note))
        row3.add_widget(btn_trans)
        row3.add_widget(Label(size_hint_x=1))
        right.add_widget(row3)
        self.add_widget(right)
    def _delete_tap(self, on_delete):
        if not self._armed:
            self._armed = True
            self.btn_delete.text = 'ТОЧНО?'
            self.btn_delete.set_base((0.45, 0.05, 0.05, 1))
            Clock.schedule_once(self._disarm, 3)
        else:
            self._armed = False
            on_delete(self.note)
    def _disarm(self, dt):
        self._armed = False
        self.btn_delete.text = 'УДАЛИТЬ'
        self.btn_delete.set_base((0.7, 0.15, 0.15, 1))
































































































































































































































































































































































































































































































































def read_stream_size(src):
































    try:
        return len(bytes(src.readAllBytes()))
    except Exception:
        buf = bytearray()
        while True:
            c = src.read()
            if c == -1 or c is None:
                break
            buf.append(c)
        return len(buf)
def build_pdf(notes):
    """Собирает PDF заметок на чистом Python (без fpdf2).
    Возвращает (bytes, текст_ошибки) — при ошибке data=None."""
    try:
        return mini_build_pdf(notes, APP_VERSION, FONT_DIR)
    except Exception as e:
        return None, str(e)[:160]
































































































































































































































































































































# ============================================================
# Офлайн-расшифровка: vosk-android (Java-библиотека) через pyjnius.
# Модель (vosk-model-small-ru-0.22, ~45 МБ) скачивается workflow при
# сборке и кладётся в APK; при первом нажатии РАСШИФРОВАТЬ
# распаковывается в приватный каталог один раз.
# ============================================================
MODEL_ZIP_REL = 'models/vosk-model-small-ru-0.22.zip'
MODEL_NAME = 'vosk-model-small-ru-0.22'
_vosk_model = None
_vosk_classes = None
def _vosk_cls():
    """Ленивые классы vosk — грузятся только при первом вызове."""
    global _vosk_classes
    if _vosk_classes is None:
        try:
            _vosk_classes = {
                'Model': autoclass('org.vosk.Model'),
                'Recognizer': autoclass('org.vosk.Recognizer'),
            }
        except Exception:
            crash_tb('VOSK_CLASSES')
            raise
    return _vosk_classes
def ensure_model_unpacked(user_data_dir):
    """Распаковывает модель из APK в приватный каталог (один раз).
    Ищет архив под разными именами (models/*.zip, assets/models/*.zip,
    private.mp3/private.tar); понимает zip, gzip-сжатый zip и tar."""
    target = os.path.join(user_data_dir, MODEL_NAME)
    if os.path.isdir(os.path.join(target, 'conf')):
        return target
    app_dir = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(app_dir, 'assets', 'models',
                     MODEL_NAME + '.zip'),
        os.path.join(app_dir, 'models', MODEL_NAME + '.zip'),
        os.path.join(app_dir, MODEL_NAME + '.zip'),
        os.path.join(app_dir, 'assets', 'private.mp3'),
        os.path.join(app_dir, 'assets', 'private.tar'),
    ]
    src = None
    for c in candidates:
        if os.path.exists(c):
            src = c
            break
    if src is None:
        raise Exception(
            'модель не найдена в APK, проверял: ' +
            ', '.join(os.path.relpath(c, app_dir) for c in candidates))
    stamp = time.time()
    try:
        try:
            if src.endswith('.mp3'):
                with gzip.open(src, 'rb') as gz, \
                        zipfile.ZipFile(gz) as zf:
                    zf.extractall(user_data_dir)
            else:
                with zipfile.ZipFile(src) as zf:
                    zf.extractall(user_data_dir)
        except Exception:
            # не zip — пробуем tar (в т.ч. gzip-сжатый tar)
            with tarfile.open(src, 'r:*') as tf:
                tf.extractall(user_data_dir)
    except Exception as e:
        raise Exception('модель не распаковалась из {}: {}'.format(
            os.path.basename(src), str(e)[:120]))
    crash_write('VOSK', 'model unpacked in {:.1f}s -> {} ({})'.format(
        time.time() - stamp, target, os.path.basename(src)))
    if os.path.isdir(os.path.join(target, 'conf')):
        return target
    if os.path.isdir(os.path.join(user_data_dir, 'conf')):
        # архив без внутренней папки — модель лежит прямо в каталоге
        return user_data_dir
    raise Exception('модель распакована, но папка conf не найдена')




def decode_audio(source_path, errors):
    """m4a/AAC -> PCM int16 через MediaExtractor + MediaCodec.
    Возвращает (bytes, sample_rate, channels) или (None, 0, 0)."""
    try:
        MediaExtractor = autoclass('android.media.MediaExtractor')
        MediaCodec = autoclass('android.media.MediaCodec')
        MediaFormat = autoclass('android.media.MediaFormat')
        BufferInfo = autoclass('android.media.MediaCodec$BufferInfo')
        AudioRecordCls = autoclass('android.media.AudioRecord')
        AudioFormatCls = autoclass('android.media.AudioFormat')
    except Exception as e:
        errors.append('autoclass: ' + str(e)[:100])
        return None, 0, 0
    ext = None
    codec = None
    pcm = bytearray()
    sr, ch = 16000, 1
    try:
        ext = MediaExtractor()
        ext.setDataSource(str(source_path))
        fmt = None
        mime = ''
        track = -1
        for i in range(int(ext.getTrackCount())):
            f = ext.getTrackFormat(i)
            m = str(f.getString(MediaFormat.KEY_MIME))
            if m.startswith('audio/'):
                track, fmt, mime = i, f, m
                break
        if track < 0:
            errors.append('аудио-дорожка не найдена')
            return None, 0, 0
        ext.selectTrack(track)
        try:
            sr = int(fmt.getInteger(MediaFormat.KEY_SAMPLE_RATE))
        except Exception:
            sr = 16000
        try:
            ch = int(fmt.getInteger(MediaFormat.KEY_CHANNEL_COUNT))
        except Exception:
            ch = 1
        codec = MediaCodec.createDecoderByType(mime)
        codec.configure(fmt, None, None, 0)
        codec.start()
        EOS = int(MediaCodec.BUFFER_FLAG_END_OF_STREAM)
        FMT_CHANGED = int(MediaCodec.INFO_OUTPUT_FORMAT_CHANGED)
        info = BufferInfo()
        in_done = False
        empty_drains = 0
        while True:
            if not in_done:
                idx = codec.dequeueInputBuffer(0)
                if idx >= 0:
                    ib = codec.getInputBuffer(idx)
                    ib.clear()
                    try:
                        n = int(ext.readSampleData(ib, 0))
                    except Exception:
                        n = -1
                    if n > 0:
                        codec.queueInputBuffer(
                            idx, 0, n, int(ext.getSampleTime()), 0)
                        ext.advance()
                    else:
                        codec.queueInputBuffer(idx, 0, 0, 0, EOS)
                        in_done = True
            drained = False
            while True:
                ob = codec.dequeueOutputBuffer(info, 10000 if in_done else 0)
                if ob >= 0:
                    drained = True
                    if info.size > 0:
                        outb = codec.getOutputBuffer(ob)
                        if outb is not None:
                            try:
                                outb.position(int(info.offset))
                                outb.limit(int(info.offset) + int(info.size))
                                chunk = bytearray(int(info.size))
                                outb.get(chunk)
                                pcm.extend(chunk)
                            except Exception as e2:
                                errors.append('pcm-copy: ' + str(e2)[:100])
                                return None, 0, 0
                    try:
                        codec.releaseOutputBuffer(ob, False)
                    except Exception:
                        pass
                    if int(info.flags) & EOS:
                        return bytes(pcm), sr, ch
                elif ob == FMT_CHANGED:
                    drained = True
                    try:
                        of = codec.getOutputFormat()
                        sr = int(of.getInteger(MediaFormat.KEY_SAMPLE_RATE))
                        ch = int(of.getInteger(MediaFormat.KEY_CHANNEL_COUNT))
                    except Exception:
                        pass
                else:
                    break
            empty_drains = 0 if drained else empty_drains + 1
            if in_done and empty_drains > 30:
                break
        return bytes(pcm), sr, ch
    except Exception as e:
        errors.append('decode: ' + str(e)[:120])
        crash_tb('DECODE')
        return None, 0, 0
    finally:
        try:
            if codec is not None:
                codec.stop()
                codec.release()
        except Exception:
            pass
        try:
            if ext is not None:
                ext.release()
        except Exception:
            pass
































































































































def resample_to_16k_mono(pcm, sr, ch):
    """Приводит PCM к моно 16 кГц (линейная интерполяция)."""
    a = array.array('h')
    if len(pcm) % 2:
        pcm = pcm[:-1]
    a.frombytes(bytes(pcm))
    if ch > 1:
        mono = [(a[i] + a[i + 1]) // 2 for i in range(0, len(a) - 1, 2)]
    else:
        mono = list(a)
    if not mono:
        return b''
    if sr == 16000:
        return array.array('h', mono).tobytes()
    ratio = float(sr) / 16000.0
    n_out = max(1, int(len(mono) / ratio))
    out = array.array('h')
    for j in range(n_out):
        posf = j * ratio
        p0 = int(posf)
        if p0 >= len(mono):
            p0 = len(mono) - 1
        p1 = min(p0 + 1, len(mono) - 1)
        frac = posf - p0
        out.append(int(mono[p0] * (1.0 - frac) + mono[p1] * frac))
    return out.tobytes()
































































def _vosk_model_if_loaded(model_dir):
    """Возвращает уже загруженную модель или создаёт её один раз."""
    global _vosk_model
    cls = _vosk_cls()
    if _vosk_model is None:
        _vosk_model = cls['Model'](model_dir)
    return _vosk_model
































































def transcribe_pcm(model_dir, pcm, errors):
    """Прогоняет PCM 16к моно через vosk. Возвращает текст."""
    global _vosk_model
    cls = _vosk_cls()
    if _vosk_model is None:
        _vosk_model = cls['Model'](model_dir)
    rec = cls['Recognizer'](_vosk_model, 16000.0)
    words = []
    CHUNK = 4800
    try:
        for i in range(0, len(pcm), CHUNK):
            chunk = pcm[i:i + CHUNK]
            if rec.acceptWaveForm(chunk, len(chunk)):
                try:
                    txt = json.loads(str(rec.getResult())).get('text', '')
                    if txt:
                        words.append(txt)
                except Exception:
                    pass
        try:
            txt = json.loads(str(rec.getFinalResult())).get('text', '')
            if txt:
                words.append(txt)
        except Exception:
            pass
    except Exception as e:
        errors.append('vosk: ' + str(e)[:120])
    finally:
        try:
            rec.close()
        except Exception:
            pass
    return ' '.join(words).strip()
































































































































def create_media_entry(data, filename, mime_type, collection, relative_path):
    """Создаёт свежую запись в MediaStore и возвращает
    (uri_obj, uri_str, размер, фактическое_имя).
    Имя в базу уходит без расширения (прошивки сами дописывают его по
    mime_type), затем читаем, что получилось фактически."""
    resolver = PythonActivity.mActivity.getContentResolver()
    base = filename.rsplit('.', 1)[0] if '.' in filename else filename
    values = ContentValues()
    values.put('title', base)
    values.put('_display_name', base)
    if mime_type:
        values.put('mime_type', mime_type)
    else:
        try:
            values.putNull('mime_type')
        except Exception:
            values.put('mime_type', '')
    values.put('relative_path', relative_path)
    uri = None
    try:
        uri = resolver.insert(collection, values)
    except Exception as e:
        print('fresh insert failed:', e)
    if uri is None:
        values2 = ContentValues()
        values2.put('title', base)
        values2.put('mime_type', mime_type)
        values2.put('relative_path', relative_path)
        try:
            uri = resolver.insert(collection, values2)
        except Exception as e:
            print('fresh base insert failed:', e)
    if uri is None:
        return None, '', -1, base
    try:
        out_stream = resolver.openOutputStream(uri)
        out_stream.write(data)
        out_stream.flush()
        out_stream.close()
    except Exception as e:
        print('fresh write failed:', e)
        return None, '', -1, base
    actual_name = base
    try:
        cursor = resolver.query(uri, None, None, None, None)
        if cursor is not None and cursor.moveToFirst():
            idx = cursor.getColumnIndex('_display_name')
            if idx >= 0:
                actual_name = str(cursor.getString(idx))
            cursor.close()
    except Exception as e:
        print('name check failed:', e)
    readback = -1
    try:
        src = resolver.openInputStream(uri)
        readback = read_stream_size(src)
        src.close()
    except Exception as e:
        print('fresh readback failed:', e)
    print('actual media name:', actual_name)
    return uri, str(uri), readback, actual_name
def save_to_music(temp_path):
    filename = 'rec_' + time.strftime('%Y%m%d_%H%M%S') + '.m4a'
    result = {'path': '', 'uri': '', 'filename': filename, 'note': None}
    if not ANDROID:
        result['path'] = temp_path
        result['note'] = 'no android modules'
        return result
    private_path = os.path.join(
        os.path.dirname(temp_path),
        filename.replace('.m4a', '_p.m4a'))
    try:
        os.rename(temp_path, private_path)
    except Exception:
        private_path = temp_path
    result['path'] = private_path
    try:
        with open(private_path, 'rb') as f:
            data = f.read()
        result['size'] = len(data)
    except Exception as e:
        result['note'] = 'read private: ' + str(e)[:120]
        return result
    sdk = 0
    try:
        sdk = int(BuildVersion.SDK_INT)
    except Exception:
        sdk = 0
    result['sdk'] = sdk
    if sdk >= 29:
        uri, uri_str, readback, actual_name = create_media_entry(
            data, filename, 'audio/mp4',
            MediaStoreAudioMedia.EXTERNAL_CONTENT_URI, RECORD_DIR)
        if uri is None:
            result['note'] = 'MediaStore: запись не создана'
            return result
        result['uri'] = uri_str
        result['readback'] = readback
        result['filename'] = actual_name or filename
        if readback <= 1:
            result['note'] = 'MediaStore пуст после записи'
        return result
    try:
        base = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_MUSIC)
        folder = os.path.join(str(base), 'Sputnik')
        if not os.path.isdir(folder):
            os.makedirs(folder)
        target = os.path.join(folder, filename)
        with open(target, 'wb') as f:
            f.write(data)
        result['readback'] = len(data)
        result['path'] = target
        return result
    except Exception as e:
        result['note'] = 'Copy: ' + str(e)[:120]
        return result
class DictaphoneApp(App):
    user_data_dir = StringProperty('')
    def __init__(self, **kwargs):
        super(DictaphoneApp, self).__init__(**kwargs)
        self.notes = []
        self.is_recording = False
        self.recorder = None
        self.temp_path = None
        self.rec_start = 0.0
        self.timer_event = None
        self.player = None
        self.play_event = None
        self.ax = 0.0
        self.ay = 0.0
        self.px = 0.0
        self.py = 0.0
        self.parallax_on = False
        self._accel_listener = None
        self._sensor_manager = None
        self.current_tag = 'Все'
        self._tag_buttons = []
        self._trans_busy = False
        self.is_paused = False
        self.rec_accum = 0.0
        self._rt_stop_flag = False
        self._rt_words = 0
        self._rt_thread = None
        self._rt_text_parts = []
        self._rt_error = ''
        if ANDROID:
            try:
                d = PythonActivity.mActivity.getExternalFilesDir(None)
                if d is not None:
                    self.user_data_dir = os.path.join(str(d.getPath()), 'Sputnik')
                else:
                    self.user_data_dir = str(
                        PythonActivity.mActivity.getFilesDir().getPath())
            except Exception:
                self.user_data_dir = os.getcwd()
        else:
            self.user_data_dir = os.path.join(
                os.path.dirname(os.path.abspath(__file__)), 'Sputnik')








        try:
            if not os.path.isdir(self.user_data_dir):
                os.makedirs(self.user_data_dir)
        except Exception:
            pass
        self.load_notes()
    def build(self):
        crash_write('BOOT', 'build() start')
        try:
            fix_thread_classloader()
            _vosk_cls()
            crash_write('BOOT', 'vosk classes preloaded on main thread')
        except Exception:
            crash_tb('BOOT_VOSK_PRELOAD')
        Window.clearcolor = (1, 1, 1, 1)
        root = FloatLayout()
        content = BoxLayout(orientation='vertical', padding=10, spacing=8)
        content.size_hint = (1, 1)
        # сдвиг всего содержимого за наклоном телефона
        with_translate(content)
        self.content_trans = getattr(content, '_trans', None)
        wm_center = with_translate(WatermarkLabel(
            text='SPUTNIK',
            font_name=FONT_BOLD,
            font_size='70sp',
            color=(0.05, 0.2, 0.5, 0.05),
        ))
        root.add_widget(wm_center)
        self.wm_trans = getattr(wm_center, '_trans', None)
































































































































        wm_corner = WatermarkLabel(
            text='SPUTNIK • v' + APP_VERSION,
            font_name=FONT_REGULAR,
            font_size='14sp',
            color=(0.05, 0.2, 0.5, 0.12),
            size_hint=(1, None),
            height=30,
        )
        def _sync_corner(inst, w):
            inst.text_size = (w, inst.height)
        wm_corner.bind(width=_sync_corner)




        wm_corner.pos_hint = {'x': 0.02, 'y': 0.005}
        root.add_widget(wm_corner)
        header = with_bg(Label(
            text='ДИКТОФОН С ЗАМЕТКАМИ',
            font_name=FONT_BOLD,
            color=(1, 1, 1, 1),
            font_size='22sp',
            size_hint_y=None,
            height=52,
        ), (0.05, 0.4, 0.75, 1))
        content.add_widget(header)
        self.lbl_status = Label(
            text='Готов к записи • долгий тап по заметке — редактировать',
            font_name=FONT_REGULAR,
            color=(0.6, 0.1, 0.1, 1),
            font_size='12sp',
            halign='left',
            valign='middle',
            size_hint_y=None,
            height=84,
        )
        def _sync_status(inst, w):
            inst.text_size = (w, inst.height)
        self.lbl_status.bind(width=_sync_status)
        content.add_widget(self.lbl_status)
        if not ANDROID and ANDROID_ERR:
            self.show_status('Сборка без Android-модулей: ' + ANDROID_ERR)
        btn_row = BoxLayout(
            orientation='horizontal',
            size_hint_y=None,
            height=70,
            spacing=8,
        )
        self.btn_record = RaiseButton(
            text='НАЧАТЬ ЗАПИСЬ',
            font_name=FONT_BOLD,
            font_size='18sp',
            base=(0.85, 0.2, 0.2, 1),
            size_hint_x=0.5,
        )
        self.btn_record.bind(on_release=self.toggle_recording)
        btn_row.add_widget(self.btn_record)
        self.btn_export = RaiseButton(
            text='ЭКСПОРТ',
            font_name=FONT_BOLD,
            font_size='14sp',
            base=(0.2, 0.5, 0.3, 1),
            size_hint_x=0.25,
        )
        self.btn_export.bind(on_release=self.export_notes)
        btn_row.add_widget(self.btn_export)
        self.btn_pdf = RaiseButton(
            text='PDF',
            font_name=FONT_BOLD,
            font_size='14sp',
            base=(0.25, 0.5, 0.6, 1),
            size_hint_x=0.25,
        )
        self.btn_pdf.bind(on_release=self.export_notes_pdf)
        btn_row.add_widget(self.btn_pdf)
        content.add_widget(btn_row)
        btn_row2 = BoxLayout(
            orientation='horizontal',
            size_hint_y=None,
            height=56,
            spacing=8,
        )
        self.btn_pause = RaiseButton(
            text='ПАУЗА',
            font_name=FONT_BOLD,
            font_size='14sp',
            base=(0.5, 0.5, 0.55, 1),
            size_hint_x=0.5,
        )
        self.btn_pause.bind(on_release=self.toggle_pause)
        btn_row2.add_widget(self.btn_pause)
        self.btn_backup = RaiseButton(
            text='БЭКАП ЗАМЕТОК',
            font_name=FONT_BOLD,
            font_size='14sp',
            base=(0.6, 0.4, 0.1, 1),
            size_hint_x=0.5,
        )
        self.btn_backup.bind(on_release=self.backup_notes)
        btn_row2.add_widget(self.btn_backup)
        content.add_widget(btn_row2)
































































        content.add_widget(Label(
            text='Записи: Music/Sputnik (общедоступная папка)',
            font_name=FONT_REGULAR,
            color=(0.2, 0.35, 0.6, 1),
            font_size='13sp',
            size_hint_y=None,
            height=24,
        ))
        self.txt_note = TextInput(
            hint_text='Текст заметки (можно оставить пустым)',
            font_name=FONT_REGULAR,








           multiline=True,
            size_hint_y=None,
            height=70,
        )
        content.add_widget(self.txt_note)
        self.txt_search = TextInput(
            hint_text='Поиск по заметкам',
            font_name=FONT_REGULAR,
            multiline=False,
            size_hint_y=None,
            height=48,
        )
        self.txt_search.bind(text=self.on_search)
        content.add_widget(self.txt_search)
        self.filter_scroll = ScrollView(do_scroll_y=False, size_hint_y=None, height=46)
        self.filter_row = BoxLayout(orientation='horizontal', size_hint=(None, 1), spacing=6)
        self.filter_row.bind(minimum_width=self.filter_row.setter('width'))
        self.filter_scroll.add_widget(self.filter_row)
        content.add_widget(self.filter_scroll)
        self.list_container = BoxLayout(orientation='vertical', size_hint_y=None, spacing=6)
        self.list_container.bind(minimum_height=self.list_container.setter('height'))
        scroll = ScrollView(do_scroll_x=False)
        scroll.add_widget(self.list_container)
        content.add_widget(scroll)
        self.refresh_filter_ui()
        self.refresh_notes_ui()
        root.add_widget(content)
        if ANDROID:
            try:
                request_permissions([
                    Permission.RECORD_AUDIO,
                    Permission.WRITE_EXTERNAL_STORAGE,
                    Permission.READ_EXTERNAL_STORAGE,
                ])
            except Exception as e:
                self.show_status('Разрешения: ' + str(e))
            self.start_parallax()
        return root
    def refresh_notes_ui(self, *args, **kwargs):
        """Пересобирает список карточек заметок с учётом метки и поиска."""
        try:
            search = kwargs.get('search')
            if search is None:
                search = getattr(self, 'search_query', '')
            if not search and getattr(self, 'txt_search', None) is not None:
                try:
                    search = (self.txt_search.text or '').strip().lower()
                except Exception:
                    search = ''
            self.list_container.clear_widgets()
            notes = list(getattr(self, 'notes', []))
            tag = getattr(self, 'current_tag', 'Все')
            if tag and tag != 'Все':
                notes = [n for n in notes if (n.get('tag') or DEFAULT_TAG) == tag]
            if search:
                notes = [n for n in notes if
                         search in str(n.get('text', '')).lower() or
                         search in str(n.get('tag', '')).lower()]
            if not notes:
                self.list_container.add_widget(Label(
                    text='Заметок пока нет',
                    font_name=FONT_REGULAR,
                    color=(0.4, 0.4, 0.45, 1),
                    size_hint_y=None,
                    height=40,
                ))
                return
            for idx, note in enumerate(notes):
                self.list_container.add_widget(NoteItem(
                    note, idx,
                    on_play=self.play_note,
                    on_share=self.share_note,
                    on_pdf=self.export_note_pdf,
                    on_delete=self.delete_note,
                    on_edit=self.edit_note,
                    on_transcribe=self.transcribe_note,
                ))
            crash_write('BOOT', 'notes list rebuilt: {}'.format(len(notes)))
        except Exception:
            crash_tb('NOTES-UI')
















    def refresh_filter_ui(self):
        """Строит строку кнопок меток: Все + существующие метки."""
        self.filter_row.clear_widgets()
        self._tag_buttons = []
        tags = all_tags(self.notes)
        if self.current_tag not in (['Все'] + tags):
            self.current_tag = 'Все'
        names = ['Все'] + sorted(tags)
        def make_btn(name):
            selected = (name == self.current_tag)
            btn = RaiseButton(
                text=name,
                font_name=FONT_REGULAR,
                font_size='11sp',
                base=(0.1, 0.35, 0.65, 1) if selected else (0.74, 0.76, 0.79, 1),
                size_hint=(None, 1),
                width=max(100, 20 + len(name) * 12),
            )
            def on_tap(*a):
                self.current_tag = name
                self.refresh_filter_ui()
                self.refresh_notes_ui(search=self.txt_search.text.strip().lower())
            btn.bind(on_release=on_tap)
            self._tag_buttons.append(btn)
            self.filter_row.add_widget(btn)
        for name in names:
            make_btn(name)
    def start_parallax(self):
        """Включает параллакс: слушаем акселерометр, сдвигаем слои."""
        try:
            ContextCls = autoclass('android.content.Context')
            SensorManagerCls = autoclass('android.hardware.SensorManager')
            SensorCls = autoclass('android.hardware.Sensor')
            sm = PythonActivity.mActivity.getSystemService(
                ContextCls.SENSOR_SERVICE)
            sensor = sm.getDefaultSensor(SensorCls.TYPE_ACCELEROMETER)
            if sensor is None:
                print('accelerometer not available')
                return
            self._accel_listener = AccelListener(self)
            self._sensor_manager = sm
            sm.registerListener(
                self._accel_listener, sensor,
                SensorManagerCls.SENSOR_DELAY_NORMAL)
            self.parallax_on = True
            Clock.schedule_interval(self.tick_parallax, 1 / 30)
        except Exception as e:
            print('accel init failed:', e)
    def tick_parallax(self, dt):
        try:
            tx = max(-1.0, min(1.0, self.ax / 9.8))
            ty = max(-1.0, min(1.0, self.ay / 9.8))
            self.px += (tx - self.px) * 0.15
            self.py += (ty - self.py) * 0.15
            if self.content_trans is not None:
                self.content_trans.x = self.px * 8
                self.content_trans.y = self.py * 6
            if self.wm_trans is not None:
                # водяной знак дальше от глаза: уходит сильнее и в другую сторону
                self.wm_trans.x = -self.px * 30
                self.wm_trans.y = -self.py * 20
        except Exception:
            pass
    def share_uri(self, uri_obj, mime_type, title):
        """Отправляет один uri через системное меню. Возвращает True/False."""
        resolver = PythonActivity.mActivity.getContentResolver()
        errors = []
        attached = []
        intent = IntentCls()
        intent.setAction(IntentCls.ACTION_SEND)
        intent.setType(mime_type)
        intent.addFlags(1)
        try:
            base_title = title.rsplit('.', 1)[0] if '.' in title else title
            intent.putExtra(IntentCls.EXTRA_TITLE, StringCls(base_title))
        except Exception as e:
            print('title extra failed:', e)
        try:
            label = cast('java.lang.CharSequence', StringCls('запись'))
            clip = ClipDataCls.newUri(
                cast('android.content.ContentResolver', resolver),
                label, uri_obj)
            intent.setClipData(clip)
            attached.append('ClipData')
        except Exception as e:
            errors.append('ClipData: ' + str(e)[:90])
        try:
            arr = ArrayListCls()
            arr.add(cast('android.os.Parcelable', uri_obj))
            intent.putParcelableArrayListExtra(IntentCls.EXTRA_STREAM, arr)
            attached.append('ArrayList')
        except Exception as e:
            errors.append('ArrayList: ' + str(e)[:90])
        try:
            intent.putExtra(IntentCls.EXTRA_STREAM,
                            cast('android.os.Parcelable', uri_obj))
            attached.append('putExtra')
        except Exception as e:
            errors.append('putExtra: ' + str(e)[:90])
        if not attached:
            print('share errors:', errors)
            self.show_status('Ошибка отправки: ' + '; '.join(errors)[:300])
            return False
        launched = False
        try:
            chooser_title = cast('java.lang.CharSequence',
                                 StringCls('Отправить запись'))
            chooser = IntentCls.createChooser(intent, chooser_title)
        except Exception as e:
            errors.append('chooser: ' + str(e)[:90])
            chooser = None
        for send_intent in ([chooser, intent] if chooser else [intent]):
            try:
                PythonActivity.mActivity.startActivity(send_intent)
                launched = True
                break
            except Exception as e:
                errors.append('start: ' + str(e)[:90])
        if launched:
            return True
        print('share errors:', errors)
        fallback = '; '.join(errors)[:300]
        try:
            view_intent = IntentCls(IntentCls.ACTION_VIEW)
            view_intent.setDataAndType(uri_obj, mime_type)
            view_intent.addFlags(1)
            PythonActivity.mActivity.startActivity(view_intent)
            self.show_status('ОТКРЫЛ ПЛЕЕР. Ошибки отправки: {}'.format(fallback))
        except Exception:
            self.show_status('Ошибка отправки: ' + (fallback or 'нет файла'))
        return False
    def edit_note(self, note):
        """Открывает окно редактирования текста и метки заметки."""
        current = note.get('text') or ''
        if current == '(без текста)':
            current = ''
















        current_tag = note.get('tag') or DEFAULT_TAG
        selected_tag = [current_tag]
        content = BoxLayout(orientation='vertical', spacing=8, padding=8)
        ti = TextInput(
            text=current,
            font_name=FONT_REGULAR,
            multiline=True,
            size_hint_y=None,
            height=180,
        )
        content.add_widget(ti)
        content.add_widget(Label(
            text='Метка записи:',
            font_name=FONT_REGULAR,
            color=(0.2, 0.2, 0.3, 1),
            font_size='12sp',
            size_hint_y=None,
            height=20,
        ))
        tag_scroll = ScrollView(do_scroll_y=False, size_hint_y=None, height=44)
        tag_row = BoxLayout(orientation='horizontal', size_hint=(None, 1), spacing=6)
        tag_row.bind(minimum_width=tag_row.setter('width'))
        tag_scroll.add_widget(tag_row)
        tag_btns = []
        def restyle():
            for name, btn in tag_btns:
                if name == selected_tag[0]:
                    btn.set_base((0.1, 0.35, 0.65, 1))
                else:
                    btn.set_base((0.78, 0.78, 0.82, 1))
        def make_tag_btn(name):
            btn = RaiseButton(
                text=name,
                font_name=FONT_REGULAR,
                font_size='11sp',
                base=(0.78, 0.78, 0.82, 1),
                size_hint=(None, 1),
                width=max(100, 20 + len(name) * 12),
            )
            def on_tap(*a):
                selected_tag[0] = name
                restyle()
            btn.bind(on_release=on_tap)
            tag_btns.append((name, btn))
            tag_row.add_widget(btn)
        make_tag_btn(DEFAULT_TAG)
        for t in all_tags(self.notes):
            if t != DEFAULT_TAG:
                make_tag_btn(t)
        restyle()
        content.add_widget(tag_scroll)
        ti_new_tag = TextInput(
            hint_text='Новая метка (необязательно, перекрывает выбор)',
            font_name=FONT_REGULAR,
            multiline=False,
            size_hint_y=None,
            height=44,
        )
        content.add_widget(ti_new_tag)
        btns = BoxLayout(orientation='horizontal', size_hint_y=None, height=52, spacing=8)
        btn_save = RaiseButton(
            text='СОХРАНИТЬ',
            font_name=FONT_BOLD,
            font_size='14sp',
            base=(0.1, 0.5, 0.25, 1),
        )
        btn_cancel = RaiseButton(
            text='ОТМЕНА',
            font_name=FONT_REGULAR,
            font_size='14sp',
            base=(0.4, 0.4, 0.45, 1),
        )
        btns.add_widget(btn_save)
        btns.add_widget(btn_cancel)
        content.add_widget(btns)
        popup = Popup(
            title='Редактировать заметку',
            content=content,
            size_hint=(0.92, 0.75),
            auto_dismiss=False,
        )
        def do_save(*a):
            new_tag = ti_new_tag.text.strip()
            if new_tag:
                note['tag'] = new_tag
            else:
                note['tag'] = selected_tag[0]
            note['text'] = ti.text.strip() or '(без текста)'
            self.save_notes()
            self.refresh_filter_ui()
            self.refresh_notes_ui(
                search=self.txt_search.text.strip().lower())
            popup.dismiss()
            self.show_status('Заметка изменена')
        def do_cancel(*a):
            popup.dismiss()
            self.show_status('Редактирование отменено')
        btn_save.bind(on_release=do_save)
        btn_cancel.bind(on_release=do_cancel)
        popup.open()
        self.show_status('Редактирование: текст и метка, затем СОХРАНИТЬ')
    def stop_play(self):
        if self.play_event:
            self.play_event.cancel()
            self.play_event = None
        if self.player:
            try:
                if self.player.isPlaying():
                    self.player.stop()
                self.player.release()
            except Exception as e:
                print('player release failed:', e)
            self.player = None
    def tick_play(self, dt):
        if not self.player:
            return
        try:
            pos = self.player.getCurrentPosition()
            dur = self.player.getDuration()
            if self.player.isPlaying() and pos < dur - 50:
                self.show_status('Воспроизведение: {} / {}'.format(
                    fmt_mmss(pos), fmt_mmss(dur)))
            else:
                self.stop_play()
                self.show_status('Воспроизведение завершено')
        except Exception:
            self.stop_play()
            self.show_status('Конец воспроизведения')
    def delete_note(self, note):
        uri_str = note.get('uri', '')
        if uri_str and uri_str != 'None' and ANDROID:
            try:
                resolver = PythonActivity.mActivity.getContentResolver()
                resolver.delete(UriCls.parse(uri_str), None, None)
            except Exception as e:
                print('delete uri failed:', e)
        path = note.get('path', '')
        if path and os.path.exists(path):
            try:
                os.remove(path)
            except Exception as e:
                print('delete file failed:', e)
        if note in self.notes:
            self.notes.remove(note)
        self.save_notes()
        self.refresh_filter_ui()
        self.refresh_notes_ui()
        self.show_status('Заметка удалена')
    def stop_timer(self):
        if self.timer_event:
            self.timer_event.cancel()
            self.timer_event = None
































































    def tick_timer(self, dt):
        if self.is_paused:
            m = int(self.rec_accum)
            self.lbl_status.text = 'ПАУЗА: {:02d}:{:02d}'.format(m // 60, m % 60)
            return
        if time.time() < getattr(self, 'status_hold', 0):




            return




        elapsed = int(self.rec_accum + (time.time() - self.rec_start))
        if self._rt_error:
            self.lbl_status.text = (
                'Идёт запись: {:02d}:{:02d} • слов: 0 • РАСП: {}'.format(
                    elapsed // 60, elapsed % 60, self._rt_error[:80]))
        else:
            self.lbl_status.text = 'Идёт запись: {:02d}:{:02d} • слов: {}'.format(
                elapsed // 60, elapsed % 60, self._rt_words)
































































    def toggle_recording(self, *args):
        if self.is_recording:
            self.stop_recording()
        else:
            self.start_recording()
    def toggle_pause(self, *args):
        if not self.is_recording:
            self.show_status('Пауза доступна только во время записи')
            return
        if not self.is_paused:
            try:
                self.recorder.pause()
            except Exception as e:
                self.show_status('Пауза не поддерживается: ' + str(e)[:80])
                return
            self.rec_accum += time.time() - self.rec_start
            self.is_paused = True
            self._rt_paused = True
            self.btn_pause.text = 'ПРОДОЛЖИТЬ'
            self.btn_pause.set_base((0.1, 0.5, 0.7, 1))
            self.tick_timer(0)
        else:
            try:




                try:




                    self.recorder.resume()




                except Exception:




                    self.recorder.start()




            except Exception as e:




                self.show_status('Не продолжить запись: ' + str(e)[:80])




                return




            self.is_paused = False
            self._rt_paused = False
            self.btn_pause.text = 'ПАУЗА'
            self.btn_pause.set_base((0.5, 0.5, 0.55, 1))
            self.show_status('Запись продолжается')
































































    def start_recording(self):
        if not ANDROID:
            if ANDROID_ERR:
                self.show_status('Android-модули не загрузились: ' + ANDROID_ERR)
            else:
                self.show_status('Запись доступна только на Android')
            return
        try:
            if not os.path.isdir(self.user_data_dir):
                os.makedirs(self.user_data_dir)
            self.temp_path = os.path.join(self.user_data_dir, 'rec_tmp.m4a')
            if os.path.exists(self.temp_path):
                os.remove(self.temp_path)
            rec = MediaRecorder()
            rec.setAudioSource(AudioSource.MIC)
            rec.setOutputFormat(OutputFormat.MPEG_4)
            rec.setAudioEncoder(AudioEncoder.AAC)
            rec.setOutputFile(self.temp_path)
            rec.prepare()
            rec.start()
            self.recorder = rec
            self.is_recording = True
            self.rec_start = time.time()
            self.rec_accum = 0.0
            self.is_paused = False
            self.btn_record.text = 'ОСТАНОВИТЬ'
            self.btn_record.set_base((0.1, 0.6, 0.3, 1))
            self.tick_timer(0)
            self.timer_event = Clock.schedule_interval(self.tick_timer, 1)
            self._rt_start()
        except Exception as e:
            self.stop_timer()
            self.is_recording = False
            self.recorder = None
            self.btn_record.text = 'НАЧАТЬ ЗАПИСЬ'
            self.btn_record.set_base((0.85, 0.2, 0.2, 1))
            self.show_status('Ошибка записи: ' + str(e))
































































    def stop_recording(self):
        rt_text = self._rt_stop_collect()
        try:
            if self.recorder:
                self.recorder.stop()
                self.recorder.release()
                self.recorder = None
            self.stop_timer()
            self.is_recording = False
            self.is_paused = False
            self.btn_record.text = 'НАЧАТЬ ЗАПИСЬ'
            self.btn_record.set_base((0.85, 0.2, 0.2, 1))
            self.publish_record(rt_text)
        except Exception as e:
            self.stop_timer()
            self.is_recording = False
            self.is_paused = False
































            self.recorder = None
            self.btn_record.text = 'НАЧАТЬ ЗАПИСЬ'
            self.btn_record.set_base((0.85, 0.2, 0.2, 1))
            self.show_status('Ошибка остановки: ' + str(e))
    def publish_record(self, rt_text=''):
        temp_path = self.temp_path
        if not temp_path or not os.path.exists(temp_path):
            self.show_status('Файл записи не найден')
            return
        note = {
            'text': ((self.txt_note.text.strip() + '\n' + rt_text)
                     if self.txt_note.text.strip() and rt_text
                     else (rt_text or self.txt_note.text.strip() or '(без текста)')),
            'date': time.strftime('%d.%m.%Y %H:%M'),
            'path': '',
            'uri': '',
            'filename': '',
            'tag': self.current_tag if self.current_tag != 'Все' else DEFAULT_TAG,
        }
        result = save_to_music(temp_path)
        note['path'] = result['path']
        note['uri'] = result['uri']
        note['filename'] = result.get('filename', '')
        if result['note']:
            note['note'] = result['note']
        self.notes.append(note)
        self.save_notes()
        self.txt_note.text = ''
        self.temp_path = None
        self.refresh_filter_ui()
        self.refresh_notes_ui()
        if result['note']:
            self.show_status('Сохранено только внутри приложения: ' + result['note'])
        else:
            self.show_status(
                'Записано: метка {}, файл {} б, uri {} б'.format(
                    note['tag'],
                    result.get('size', -1),
                    result.get('readback', -1)))
    def export_note_pdf(self, note):
        """PDF одной заметки."""
        data, pdf_err = build_pdf([note])
        if data is None:
            self.show_status('PDF не собрался: ' + (pdf_err or 'неизвестная ошибка'))
            return
        filename = 'note_' + time.strftime('%Y%m%d_%H%M%S') + '.pdf'
        self._save_pdf(data, filename, 1)
    def export_notes_pdf(self, *args):
        """PDF всех заметок."""
        if not self.notes:
            self.show_status('PDF: заметок нет — экспортировать нечего')
            return
        data, pdf_err = build_pdf(self.notes)
        if data is None:
            self.show_status('PDF не собрался: ' + (pdf_err or 'неизвестная ошибка'))
            return
        filename = 'notes_' + time.strftime('%Y%m%d_%H%M%S') + '.pdf'
        self._save_pdf(data, filename, len(self.notes))
    def _save_pdf(self, data, filename, count):
        if not ANDROID:
            try:
                path = os.path.join(self.user_data_dir, filename)
                with open(path, 'wb') as f:
                    f.write(data)
                self.show_status('PDF (без Android): ' + path)
            except Exception as e:
                self.show_status('PDF не удался: ' + str(e)[:100])
            return
        sdk = 0
        try:
            sdk = int(BuildVersion.SDK_INT)
        except Exception:
            sdk = 0
        if sdk >= 29:
            uri, uri_str, readback, actual_name = create_media_entry(
                data, filename, 'application/pdf',
                MediaStoreDownloads.EXTERNAL_CONTENT_URI, EXPORT_DIR)
            if uri is None or readback != len(data):
                self.show_status(
                    'PDF не удался: файл {} б, uri {} б'.format(
                        len(data), readback))
                return
            self.share_uri(uri, 'application/pdf', actual_name or filename)
            self.show_status(
                'PDF: {} сохранён в {} ({} б)'.format(
                    'заметка' if count == 1 else 'заметки, всего {}'.format(count),
                    EXPORT_DIR, readback))
            return
        try:
            base = Environment.getExternalStoragePublicDirectory(
                Environment.DIRECTORY_DOWNLOADS)
            folder = os.path.join(str(base), 'Sputnik')
            if not os.path.isdir(folder):
                os.makedirs(folder)
            with open(os.path.join(folder, filename), 'wb') as f:
                f.write(data)
            self.show_status(
                'PDF: сохранён в {}'.format(
                    os.path.join('Download/Sputnik', filename)))
        except Exception as e:
            self.show_status('PDF не удался: ' + str(e)[:120])
    def export_notes(self, *args):
        if not self.notes:
            self.show_status('Экспорт: заметок нет — экспортировать нечего')
            return
        lines = [
            'Sputnik — заметки (v' + APP_VERSION + ')',
            'Экспорт: ' + time.strftime('%d.%m.%Y %H:%M'),
            'Всего заметок: {}'.format(len(self.notes)),
            '',
        ]
        for i, note in enumerate(self.notes):
            lines.append('--- Заметка {}'.format(i + 1))
            lines.append('Дата: ' + note.get('date', ''))
            lines.append('Метка: ' + (note.get('tag') or DEFAULT_TAG))
            lines.append('Текст: ' + (note.get('text') or '(без текста)'))
            lines.append('Файл: ' + (note.get('filename') or '-'))
            lines.append('')
        text = '\n'.join(lines)
        data = text.encode('utf-8')
        filename = 'notes_' + time.strftime('%Y%m%d_%H%M%S') + '.txt'
        if not ANDROID:
            try:
                path = os.path.join(self.user_data_dir, filename)
                with open(path, 'wb') as f:
                    f.write(data)
                self.show_status('Экспорт (без Android): ' + path)
            except Exception as e:
                self.show_status('Экспорт не удался: ' + str(e)[:100])
            return
        sdk = 0
        try:
            sdk = int(BuildVersion.SDK_INT)
        except Exception:
            sdk = 0
        if sdk >= 29:
            uri, uri_str, readback, actual_name = create_media_entry(
                data, filename, 'text/plain',
                MediaStoreDownloads.EXTERNAL_CONTENT_URI, EXPORT_DIR)
            if uri is None or readback != len(data):
                self.show_status(
                    'Экспорт не удался: файл {} б, uri {} б'.format(
                        len(data), readback))
                return
            launched = self.share_uri(uri, 'text/plain', actual_name or filename)
            if launched:
                self.show_status(
                    'Экспорт [txt]: {} заметок, файл {} б — сохранён в {}'.format(
                        len(self.notes), readback, EXPORT_DIR))
            return
        try:
            base = Environment.getExternalStoragePublicDirectory(
                Environment.DIRECTORY_DOWNLOADS)
            folder = os.path.join(str(base), 'Sputnik')
            if not os.path.isdir(folder):
                os.makedirs(folder)
            with open(os.path.join(folder, filename), 'wb') as f:
                f.write(data)
            self.show_status(
                'Экспорт: {} заметок сохранено в {}'.format(
                    len(self.notes), os.path.join('Download/Sputnik', filename)))
        except Exception as e:
            self.show_status('Экспорт не удался: ' + str(e)[:120])
    def play_note(self, note):
        if not ANDROID:
            self.show_status('Воспроизведение доступно на Android')
            return
        uri_str = note.get('uri', '')
        path = note.get('path', '')
        errors = []
        self.stop_play()
        def start_with(p):
            p.prepare()
            p.start()
            self.player = p
            self.play_event = Clock.schedule_interval(self.tick_play, 0.5)
            self.tick_play(0)
            return True
        def try_path():
            if not path or not os.path.exists(path):
                return None
            try:
                p = MediaPlayer()
                p.setDataSource(path)
                return start_with(p)
            except Exception as e:
                errors.append('path: ' + str(e)[:60])
                return None
        def try_pfd():
            if not uri_str or uri_str == 'None':
                return None
            try:
                resolver = PythonActivity.mActivity.getContentResolver()
                pfd = resolver.openFileDescriptor(UriCls.parse(uri_str), 'r')
                p = MediaPlayer()
                p.setDataSource(pfd.getFileDescriptor())
                return start_with(p)
            except Exception as e:
                errors.append('pfd: ' + str(e)[:60])
                return None
        def try_copy():
            if not path or not os.path.exists(path):
                return None
            try:
                tmp = os.path.join(self.user_data_dir, 'play_tmp.m4a')
                with open(path, 'rb') as f:
                    data = f.read()
                with open(tmp, 'wb') as f:
                    f.write(data)
                p = MediaPlayer()
                p.setDataSource(tmp)
                return start_with(p)
            except Exception as e:
                errors.append('copy: ' + str(e)[:60])
                return None
        started = try_path() or try_pfd() or try_copy()
        if not started:
            self.show_status('Ошибка воспроизведения: ' + (errors[0] if errors else 'нет файла'))
            print('play errors:', errors)
    def share_note(self, note):
        if not ANDROID:
            self.show_status('Отправка доступна на Android')
            return
        resolver = PythonActivity.mActivity.getContentResolver()
        uri_str = note.get('uri', '')
        private_path = note.get('path', '')
        filename = note.get('filename') or 'Sputnik запись'
        if not private_path or not os.path.exists(private_path):
            self.show_status('Частная копия записи не найдена')
            return
        try:
            with open(private_path, 'rb') as f:
                data = f.read()
        except Exception as e:
            self.show_status('Частная копия не читается: ' + str(e)[:100])
            return
        private_size = len(data)
        uri_obj = None
        uri_size = -1
        if uri_str and uri_str != 'None':
            try:
                uri_obj = UriCls.parse(uri_str)
                src = resolver.openInputStream(uri_obj)
                uri_size = read_stream_size(src)
                src.close()
            except Exception as e:
                print('old uri dead:', e)
                uri_obj = None
                uri_size = -1
        fresh_msg = ''
        if uri_obj is None or uri_size != private_size:
            if uri_obj is not None:
                try:
                    resolver.delete(uri_obj, None, None)
                except Exception:
                    pass
            uri_obj, uri_str2, readback, actual_name = create_media_entry(
                data, filename, 'audio/mp4',
                MediaStoreAudioMedia.EXTERNAL_CONTENT_URI, RECORD_DIR)
            if uri_obj is not None and readback == private_size:
                note['uri'] = uri_str2
                uri_size = readback
                if actual_name:
                    filename = actual_name
                self.save_notes()
                fresh_msg = ' (свежая запись)'
            else:
                self.show_status(
                    'Свежая запись не удалась: файл {} б, uri {} б'.format(
                        private_size, readback))
                return
        launched = self.share_uri(uri_obj, 'audio/mp4', filename)
        if launched:
            self.show_status('Отправка [mp4]: файл {} б, uri {} б{}'.format(
                private_size, uri_size, fresh_msg))
    def transcribe_note(self, note):
        """Запускает офлайн-расшифровку аудио заметки (vosk, без интернета)."""
        if not ANDROID:
            self.show_status('Расшифровка доступна только на Android')
            return
        if getattr(self, '_trans_busy', False):
            self.show_status('Дождитесь окончания текущей расшифровки')
            return
        path = self._transcribe_audio_path(note)
        if not path:
            self.show_status('Аудиофайл записи не найден')
            return
        self._trans_busy = True
        self.show_status('Расшифровка: готовлю модель...')
        try:
            t = threading.Thread(
                target=self._transcribe_worker, args=(note, path))
            t.daemon = True
            t.start()
        except Exception as e:
            self._trans_busy = False
            self.show_status('Не запустить поток расшифровки: ' + str(e)[:100])
































































    def _transcribe_audio_path(self, note):
        """Путь к аудио заметки: приватный файл или копия из uri."""
        path = note.get('path', '')
        if path and os.path.exists(path):
            return path
        uri_str = note.get('uri', '')
        if uri_str and uri_str != 'None':
            try:
                resolver = PythonActivity.mActivity.getContentResolver()
                src = resolver.openInputStream(UriCls.parse(uri_str))
                tmp = os.path.join(self.user_data_dir, 'trans_tmp.m4a')
                try:
                    data = bytes(src.readAllBytes())
                except Exception:
                    buf = bytearray()




                    while True:
                        c = src.read()
                        if c == -1 or c is None:
                            break
                        buf.append(c)
                    data = bytes(buf)
                src.close()
                with open(tmp, 'wb') as f:
                    f.write(data)
                return tmp
            except Exception as e:
                print('transcribe uri read failed:', e)
        return None
































































    def _transcribe_worker(self, note, path):
        """Весь тяжёлый путь в фоновом потоке; в интерфейс — через Clock."""
        fix_thread_classloader()
        errors = []
        result = {'text': '', 'err': ''}
        try:
            self._status_async('Расшифровка: распаковываю модель...')
            model_dir = ensure_model_unpacked(self.user_data_dir)
            self._status_async('Расшифровка: декодирую аудио...')
            pcm, sr, ch = decode_audio(path, errors)
            if not pcm:
                raise Exception(
                    '; '.join(errors) or 'декодер не вернул данные')
            pcm16 = resample_to_16k_mono(pcm, sr, ch)
            if not pcm16:
                raise Exception('декодер вернул пустой звук')
            secs = len(pcm16) / 32000.0
            self._status_async('Расшифровка: распознаю {} сек...'.format(
                round(secs, 1)))
            text = transcribe_pcm(model_dir, pcm16, errors)
            if not text:
                raise Exception(
                    '; '.join(errors) or 'речь не распознана')
            result['text'] = text
        except Exception as e:
            crash_tb('TRANSCRIBE')
            result['err'] = str(e)[:150]
        def _done(dt):
            self._trans_busy = False
            if result['text']:
                note['text'] = result['text']
                self.save_notes()
                self.refresh_notes_ui()
                self.show_status(
                    'Расшифровка готова: {} симв. вписано в заметку'.format(
                        len(result['text'])))
            else:
                self.show_status('Расшифровка не удалась: ' +
                                 (result['err'] or '?'))
        Clock.schedule_once(_done, 0)
    
    def on_search(self, *args):
        try:
            value = args[1] if len(args) > 1 else self.txt_search.text
        except Exception:
            value = ''
        self.search_query = (value or '').strip().lower()
        self.refresh_notes_ui()
































































    def backup_notes(self, *args):
        """Кладёт копию заметок в Download/Sputnik с датой в имени."""
        try:
            data = json.dumps(
            self.notes, ensure_ascii=False, indent=2).encode('utf-8')
        except Exception as e:
            self.show_status('Бэкап: заметки не читаются: ' + str(e)[:80])
            return
        filename = 'notes_backup_' + time.strftime('%Y%m%d_%H%M%S') + '.json'
        if not ANDROID:
            try:
                path = os.path.join(self.user_data_dir, filename)
                with open(path, 'wb') as f:
                    f.write(data)
                self.show_status('Бэкап (без Android): ' + path)
            except Exception as e:
                self.show_status('Бэкап не удался: ' + str(e)[:100])
            return
        try:
            sdk = int(BuildVersion.SDK_INT)
        except Exception:
            sdk = 0
        if sdk >= 29:
            uri, uri_str, readback, actual_name = create_media_entry(
                data, filename, 'application/json',
                MediaStoreDownloads.EXTERNAL_CONTENT_URI, EXPORT_DIR)
            if uri is None or readback != len(data):
                self.show_status('Бэкап не удался: файл {} б, uri {} б'.format(
                    len(data), readback))
                return
            self.show_status('Бэкап: {} заметок в {}'.format(
                len(self.notes), EXPORT_DIR))
            return
        try:
            base = Environment.getExternalStoragePublicDirectory(
                Environment.DIRECTORY_DOWNLOADS)
            folder = os.path.join(str(base), 'Sputnik')
            if not os.path.isdir(folder):
                os.makedirs(folder)
            with open(os.path.join(folder, filename), 'wb') as f:
                f.write(data)
            self.show_status('Бэкап: {} заметок в Download/Sputnik'.format(
                len(self.notes)))
        except Exception as e:
            self.show_status('Бэкап не удался: ' + str(e)[:120])
































































    def _rt_start(self):
        """Параллельное распознавание с микрофона (vosk, офлайн)."""
        try:
            self._rt_stop_flag = False
            self._rt_paused = False
            self._rt_words = 0
            self._rt_text_parts = []
            self._rt_error = ''
            self._rt_thread = threading.Thread(
                target=self._rt_worker, daemon=True)
            self._rt_thread.start()
        except Exception as e:
            print('realtime start failed:', e)
    def _rt_worker(self):
        fix_thread_classloader()
        rec = None
        audio = None
        try:
            self._rt_error = 'модель готовится...'
            model_dir = ensure_model_unpacked(self.user_data_dir)
            cls = _vosk_cls()
            rec = cls['Recognizer'](_vosk_model_if_loaded(model_dir), 16000.0)
            self._rt_error = ''
            min_buf = int(AudioRecordCls.getMinBufferSize(
                16000,
                int(AudioFormatCls.CHANNEL_IN_MONO),
                int(AudioFormatCls.ENCODING_PCM_16BIT)))
            if min_buf <= 0:
                self._rt_error = 'AudioRecord: буфер не получен'
                return
            audio = AudioRecordCls(
                int(AudioSource.MIC), 16000,
                int(AudioFormatCls.CHANNEL_IN_MONO),
                int(AudioFormatCls.ENCODING_PCM_16BIT),
                max(min_buf * 4, 16000))
            audio.startRecording()








            buf = array.array('h', [0] * 1600)
            while not self._rt_stop_flag:
                if self._rt_paused:
                    time.sleep(0.10)
                    continue
                n = int(audio.read(buf, 0, 1600))
                if n <= 0:
                    time.sleep(0.01)
                    continue
                try:
                    pcm = array.array('h', bytes(buf)[:n * 2])
                except Exception:
                    pcm = array.array('h',
                                      [int(buf[i]) for i in range(n)])
                if rec.acceptWaveForm(pcm.tobytes(), len(pcm) * 2):
                    self._rt_consume(rec)
            try:
                fr = json.loads(str(rec.getFinalResult()))
                ftxt = fr.get('text', '')
                if ftxt:
                    self._rt_text_parts.append(ftxt)
            except Exception:
                pass
        except Exception as e:
            self._rt_error = 'audio: ' + str(e)[:100]
            crash_tb('RT')
        finally:
            try:
                if rec is not None:
                    rec.close()
            except Exception:
                pass
            if audio is not None:
                try:
                    audio.stop()
                    audio.release()
                except Exception:
                    pass
    def _rt_consume(self, rec):
        try:
            j = json.loads(str(rec.getResult()))
            txt = j.get('text', '')
            if txt:
                self._rt_text_parts.append(txt)
        except Exception:
            pass
        words = sum(len(t.split()) for t in self._rt_text_parts)
        try:
            pj = json.loads(str(rec.getPartialResult()))
            ptxt = pj.get('partial', '')
            if ptxt:
                words += len(ptxt.split())
        except Exception:
            pass
        self._rt_words = words
    def _rt_stop_collect(self):
        """Останавливает живое распознавание, возвращает накопленный текст."""
        self._rt_stop_flag = True
        self._rt_paused = False
        t = getattr(self, '_rt_thread', None)
        if t is not None and t.is_alive():
            try:
                t.join(3.0)
            except Exception:
                pass
        self._rt_thread = None
        text = ' '.join(getattr(self, '_rt_text_parts', [])).strip()
        if getattr(self, '_rt_error', ''):
            crash_write('RT', self._rt_error)
        return text
































































    def _status_async(self, text):
        """Обновить статус из фонового потока безопасно."""
        try:
            Clock.schedule_once(lambda dt, t=text: self.show_status(t), 0)
        except Exception:
            self.show_status(text)
































































    def load_notes(self):
        self.notes = []
        base_dir = getattr(self, 'user_data_dir', '.')
        path = os.path.join(base_dir, NOTES_FILE)
        data = None
        try:
            if os.path.exists(path):
                with open(path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
        except Exception as e:
            crash_write('NOTES', 'основной файл побился: ' + str(e)[:120])
            data = None
        if not isinstance(data, list):
            try:
                bak = os.path.join(base_dir, NOTES_BAK)
                if os.path.exists(bak):
                    with open(bak, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    if isinstance(data, list):
                        crash_write('NOTES', 'восстановлено из бэкапа: {} заметок'.format(len(data)))
            except Exception as e:
                print('load backup error:', e)
                data = None
        if isinstance(data, list):
            self.notes = data
        for n in self.notes:
            if not n.get('tag'):
                n['tag'] = DEFAULT_TAG
































































    def save_notes(self):
        try:
            if not os.path.isdir(self.user_data_dir):
                os.makedirs(self.user_data_dir)
            path = os.path.join(self.user_data_dir, NOTES_FILE)
            data = json.dumps(self.notes, ensure_ascii=False, indent=2)
            with open(path, 'w', encoding='utf-8') as f:
                f.write(data)
            try:
                with open(os.path.join(self.user_data_dir, NOTES_BAK),
                          'w', encoding='utf-8') as f:
                    f.write(data)
            except Exception as e:
                print('backup write error:', e)
        except Exception as e:
            print('save_notes error:', e)
    def show_status(self, text):




        self.lbl_status.text = text




        try:




            if str(text).startswith(('Не ', 'Ошибка', 'Пауза не')):




                self.status_hold = time.time() + 6




            else:




                self.status_hold = 0




        except Exception:




            self.status_hold = 0




        print('[STATUS]', text)




def _crash_hook(t, v, tb):
    try:
        import traceback
        crash_write('CRASH', ''.join(traceback.format_exception(t, v, tb)))
    except Exception:
        pass
    sys.__excepthook__(t, v, tb)
sys.excepthook = _crash_hook
if __name__ == "__main__":
    try:
        DictaphoneApp().run()
    except Exception:
        import traceback
















        txt = traceback.format_exc()
        crash_write('RUN', txt)
        print("[CRASH]\n" + txt)          # попадёт и в logcat
















        try:
            from kivy.core.window import Window
            from kivy.uix.label import Label
















            Window.clearcolor = (0.1, 0.1, 0.1, 1)
            lbl = Label(text=txt, halign="left", valign="top",
                        color=(1, 0.4, 0.4, 1),
                        font_size="11sp")
            lbl.bind(size=lambda i, s: setattr(i, "text_size", s))
            Window.add_widget(lbl)
        except Exception:
            pass
















        raise