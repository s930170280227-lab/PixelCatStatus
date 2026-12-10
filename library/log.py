# SPDX-License-Identifier: GPL-3.0-or-later
#
# turing-smart-screen-python - a Python system monitor and library for USB-C displays like Turing Smart Screen or XuanFang
# https://github.com/mathoudebine/turing-smart-screen-python/
#
# Copyright (C) 2021 Matthieu Houdebine (mathoudebine)
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

# Configure logging format
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path


def _log_file_path() -> Path:
    if sys.platform == 'win32':
        base = Path(os.getenv('APPDATA', str(Path.home()))) / 'PixelCatStatus'
    else:
        base = Path.home() / '.pixelcatstatus'
    log_dir = base / 'logs'
    log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir / 'pixelcat.log'


_handlers = [logging.StreamHandler()]
try:
    _handlers.insert(0, RotatingFileHandler(_log_file_path(), maxBytes=1000000, backupCount=1, encoding='utf-8'))
except OSError:
    pass

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=_handlers,
    datefmt='%Y-%m-%d %H:%M:%S')

logger = logging.getLogger('turing')
logger.setLevel(logging.INFO)
