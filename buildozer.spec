[app]
title = MICROFON
package.name = sputnik
package.domain = org.vodolei
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,ttf,am,conf,graph,phonet,rec,wav,ivf,zip
source.include_patterns = model/*,model/**/*,assets/models/*.zip
version.filename = %(source.dir)s/main.py
version.regex = APP_VERSION = ['"]([^'"]*)['"]
icon.filename = %(source.dir)s/icon.png
presplash.filename = %(source.dir)s/presplash.png
sdl2.version = 2.26.5

#android.skip_update = True
p4a.branch = v2026.05.09
requirements = python3==3.11.9,hostpython3==3.11.9,kivy,pyjnius
orientation = portrait
fullscreen = 0
android.permissions = RECORD_AUDIO,READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE,MANAGE_EXTERNAL_STORAGE
android.gradle_dependencies = com.alphacephei:vosk-android:0.3.47,net.java.dev.jna:jna:5.13.0@aar
android.gradle_repositories = mavenCentral
android.api = 34
android.build_tools_version = 34.0.0
android.minapi = 26
android.archs = arm64-v8a
android.allow_backup = True
android.accept_sdk_license = True
android.update_sdk = True
android.add_gradle_repositories
log_level = 2
warn_on_root = 1

[buildozer]
log_level = 2
warn_on_root = 1
