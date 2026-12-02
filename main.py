# -*- coding: utf-8 -*-
import os
import json
import time

from kivy.app import App
from kivy.clock import Clock
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.scrollview import ScrollView
from kivy.uix.popup import Popup
from kivy.core.window import Window
from kivy.graphics import (Color, Rectangle, PushMatrix, PopMatrix, Rotate,
                           Translate)

FONT_REGULAR = 'fonts/Montserrat-Regular.ttf'
FONT_BOLD = 'fonts/Montserrat-Bold.ttf'

ANDROID = False
ANDROID_ERR = ''
try:
    from jnius import autoclass, cast, PythonJavaClass, java_method
    from android.permissions import request_permissions, Permission
    ANDROID = True
    MediaRecorder = autoclass('android.media.MediaRecorder')
    AudioSource = autoclass('android.media.MediaRecorder$AudioSource')
    OutputFormat = autoclass('android.media.MediaRecorder$OutputFormat')
    AudioEncoder = autoclass('android.media.MediaRecorder$AudioEncoder')
    Environment = autoclass('android.os.Environment')
    BuildVersion = autoclass('android.os.Build$VERSION')
    ContentValues = autoclass('android.content.ContentValues')
    MediaStoreAudio = autoclass('android.provider.MediaStore$Audio$Media')
    MediaStoreDownloads = autoclass('android.provider.MediaStore$Downloads')
    MediaPlayer = autoclass('android.media.MediaPlayer')
    IntentCls = autoclass('android.content.Intent')
    ClipDataCls = autoclass('android.content.ClipData')
    StringCls = autoclass('java.lang.String')
    ArrayListCls = autoclass('java.util.ArrayList')
    UriCls = autoclass('android.net.Uri')
    FileCls = autoclass('java.io.File')
    PythonActivity = autoclass('org.kivy.android.PythonActivity')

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
except Exception:
    ANDROID = False

RECORD_DIR = 'Music/Sputnik'
EXPORT_DIR = 'Download/Sputnik'
NOTES_FILE = 'notes.json'
APP_VERSION = '1.8'
LONG_TAP_SEC = 0.8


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
    """Кнопка
