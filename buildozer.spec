[app]
title = MICROFON
package.name = sputnik
package.domain = org.vodolei
source.dir = .
source.include_exts = py,png,jpg,kv,txt,ttf
version.filename = %(source.dir)s/main.py
version.regex = APP_VERSION = ['"]([^'"]*)['"]
icon.filename = %(source.dir)s/icon.png
presplash.filename = %(source.dir)s/presplash.png

android.skip_update = True
p4a.branch = v2026.05.09
requirements = python3==3.11.9,hostpython3==3.11.9,kivy,pyjnius,fpdf2,pillow,fonttools,defusedxml
orientation = portrait
fullscreen = 0
android.permissions = RECORD_AUDIO
android.api = 34
android.minapi = 24
android.archs = arm64-v8a
android.allow_backup = True

log_level = 2
warn_on_root = 1

[buildozer]
log_level = 2
warn_on_root = 1
