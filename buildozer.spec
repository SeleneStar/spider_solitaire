[app]

title = 蜘蛛纸牌
package.name = spidersolitaire
package.domain = org.yangbx

source.dir = .
source.include_exts = py,otf,ttf,txt,png,jpg
source.include_patterns = assets/*.png,assets/fonts/*,spider_core/*.py,spider_ui/*.py,spider_solver.py
source.exclude_dirs = .venv,.buildozer-venv,.git,tests,work,work_*,build,dist,release,packaging,__pycache__,.pytest_cache
source.exclude_patterns = spider_solitaire.py,启动*,*.bat,*.command,*.sh,*.spec

version = 2.1.1
# charset-normalizer is a transitive dependency of Kivy's requests package.
# 3.3.2 provides the portable py3-none-any wheel usable by p4a's host pip;
# newer Android-targeted CPython wheels are rejected by that install step.
requirements = python3,kivy==2.3.1,platformdirs==4.16.0,charset-normalizer==3.3.2

orientation = landscape
fullscreen = 1
icon.filename = %(source.dir)s/assets/icon.png

android.archs = arm64-v8a
android.api = 34
android.minapi = 24
android.permissions =
android.allow_backup = True
android.accept_sdk_license = True
android.skip_update = True
android.presplash_color = #061d17
android.logcat_filters = *:S python:D

[buildozer]

log_level = 2
warn_on_root = 1
