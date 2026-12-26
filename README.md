# PixelCatStatus

A lightweight, portable Windows desktop application for displaying your personal status on a 3.5-inch USB secondary screen.

輕量化、可攜式 Windows 桌面狀態管理工具，透過 3.5 吋 USB 副螢幕顯示目前的工作與生活狀態。

> Prefer to start in the background? [PixelCatStatusTray](https://github.com/s930170280227-lab/PixelCatStatusTray) shows your status on hover and opens a compact panel on right-click.
>
> 想讓程式啟動時只顯示系統匣圖示？試試 [PixelCatStatusTray 系統匣版](https://github.com/s930170280227-lab/PixelCatStatusTray)。滑鼠移到圖示上就能查看狀態，按右鍵即可開啟切換面板。
>
> [PixelCatRust](https://github.com/s930170280227-lab/PixelCatRust) is the Rust tray edition with five built-in themes and image or text buttons.
>
> 另有 [PixelCatRust 系統匣版](https://github.com/s930170280227-lab/PixelCatRust)，以 Rust 開發，內建五款造型，支援圖片與文字按鈕。

![License](https://img.shields.io/badge/license-GPL--3.0--or--later-blue)
![Platform](https://img.shields.io/badge/platform-Windows-0078D4)
![Python](https://img.shields.io/badge/Python-3.11-3776AB)

[English](#english) | [繁體中文](#繁體中文)

## English

### Overview

PixelCatStatus lets you switch between personal statuses and display a corresponding image or animation, status label, and clock on a USB secondary screen. It is designed for desks, offices, and laboratories.

### Features

- One-click status switching and USB screen synchronization.
- Nine built-in pixel-art cat illustrations.
- Add, delete, rename, reorder, and customize statuses and display text.
- Import PNG, JPG/JPEG, and animated GIF files, including drag-and-drop from Windows Explorer.
- Live image preview and automatic aspect-ratio-preserving scaling.
- One independent image file per status, named after the status.
- System tray controls and optional Windows startup (packaged EXE only).
- Partial screen updates to reduce USB data transfer.
- Portable settings and images stored next to the application.

### System requirements

- Windows 10 or 11.
- Turing Smart Screen 3.5-inch, 480 × 320 in landscape orientation (`USB35INCHIPSV2`). Other screen models are not verified.
- Python 3.11 and Tkinter when running from source.

The current application interface is in Traditional Chinese.

### Getting started

#### Run the packaged application

Select **Code → Download ZIP** on GitHub and extract the ZIP to a writable folder. Connect the USB screen and run `Windows/PixelCatStatus.exe`. Python is not required. For a portable copy, keep the EXE and the adjacent `status_images/` folder together. Copy `settings.json` too if you want to keep your preferences.

#### Run from source

Download or clone this repository. Open a terminal in the `Source/` folder and run the following commands.

```powershell
python -m pip install -r requirements.txt
python app.py
```

Alternatively, if you use Conda, create the environment once:

```powershell
conda create -n catstatus python=3.11 tk -y
conda activate catstatus
python -m pip install -r requirements.txt
python app.py
```

The included `run_python.bat` uses the `catstatus` Conda environment.

#### Build a Windows executable

In the `Source/` folder, activate your Python environment and run the following commands.

```powershell
python -m pip install -r requirements.txt "pyinstaller>=6,<7"
python -m PyInstaller --noconfirm --clean PixelCatStatus.spec
```

Alternatively, run `build_exe.bat` with the `catstatus` Conda environment available.

The build creates `Source/dist/PixelCatStatus.exe` and its adjacent `status_images/` folder. Back up any existing output before rebuilding. To publish an update, copy the rebuilt EXE to `Windows/PixelCatStatus.exe` and check that both folders contain the intended sample images.

### Usage

1. Connect the compatible USB display and launch the application.
2. Select a status in the main window. The corresponding image and status text are displayed on the USB screen when connected.
3. Open **管理狀態** (Manage Statuses) to add, delete, rename, reorder, or edit statuses and images.
4. Click **儲存並套用** (Save and Apply) to commit your changes.
5. Use the system tray menu to switch statuses, reopen the window, enable startup, or exit.

Each status has its own image in `status_images/`. Adding a status without choosing a new image copies the selected status's image into a separate file. Renaming a status renames its image; deleting a status removes its associated image. Canceling edits leaves the saved images unchanged.

### Data storage

`settings.json` is created on first launch. Status settings and images are stored beside the executable or source application. The application directory must be writable. USB driver diagnostic logs are stored under `%APPDATA%/PixelCatStatus/logs/` on Windows.

When sharing the application, remove personal settings and ensure that `status_images/` contains only images you intend to publish. The build process copies the current images into the packaged application.

## 繁體中文

### 專案介紹

PixelCatStatus 是一款輕量化桌面狀態管理工具，適用於個人工作桌、辦公室及實驗室。使用者可快速切換目前的狀態，並將對應圖片、動畫、狀態文字及即時時鐘同步顯示於 USB 副螢幕。

### 主要功能

- 一鍵切換狀態，並即時同步至 USB 副螢幕。
- 內建九張像素風貓咪狀態圖片。
- 支援新增、刪除、重新命名及排序狀態，自訂顯示文字。
- 支援 PNG、JPG/JPEG 及動態 GIF，可直接由 Windows 檔案總管拖曳匯入。
- 即時圖片預覽及自動等比例縮放。
- 每個狀態綁定一張獨立圖片，並以狀態名稱命名。
- 系統匣快捷操作及選擇性開機自動啟動（限打包後的 EXE）。
- 局部畫面更新，降低 USB 資料傳輸量。
- 可攜式設計，設定及圖片皆儲存於程式所在目錄。

### 系統需求

- Windows 10 或 Windows 11。
- Turing Smart Screen 3.5 吋 USB 副螢幕，橫向解析度 480 × 320（`USB35INCHIPSV2`）。其他螢幕型號尚未驗證。
- 從原始碼執行時，需 Python 3.11 及 Tkinter。

### 安裝與執行

#### 使用執行檔

在 GitHub 選擇 **Code → Download ZIP**，解壓縮到可寫入的資料夾。接上 USB 副螢幕後，開啟「Windows」資料夾，雙擊 `PixelCatStatus.exe` 即可使用，無須安裝 Python。若只想保留執行版，將 EXE 和同層的 `status_images/` 一起複製即可。若要保留既有設定，也請複製 `settings.json`。

#### 使用 Python 執行

下載或複製本專案後，在「Source」資料夾開啟終端機，執行下列指令。

```powershell
python -m pip install -r requirements.txt
python app.py
```

若使用 Conda，可先建立環境：

```powershell
conda create -n catstatus python=3.11 tk -y
conda activate catstatus
python -m pip install -r requirements.txt
python app.py
```

也可在已有 `catstatus` Conda 環境的情況下執行 `run_python.bat`。

#### 自行打包 EXE

在「Source」資料夾開啟終端機，啟用 Python 環境後執行下列指令。

```powershell
python -m pip install -r requirements.txt "pyinstaller>=6,<7"
python -m PyInstaller --noconfirm --clean PixelCatStatus.spec
```

若已建立 `catstatus` Conda 環境，也可以直接執行 `build_exe.bat`。

打包後，`Source/dist/` 會包含 `PixelCatStatus.exe` 和 `status_images/`。重新打包前請先備份舊的輸出資料夾。發布新版時，請用新建的 EXE 更新 `Windows/PixelCatStatus.exe`，並確認兩份圖片資料夾都只含預計公開的範例圖。

### 使用方式

1. 連接 USB 副螢幕並開啟程式。
2. 於主視窗選擇目前的狀態，連線成功後即可同步顯示於副螢幕。
3. 點選「管理狀態」，新增、刪除、重新命名、排序或更換圖片。
4. 點選「儲存並套用」，使變更正式生效。
5. 可透過右下角系統匣進行狀態切換、開啟控制視窗、設定開機自動啟動或結束程式。

每個狀態皆對應 `status_images/` 中的獨立圖片。新增狀態時若未選擇圖片，程式會複製目前選取狀態的圖片並建立同名的新檔案。修改狀態名稱會同步修改圖片檔名；刪除狀態會移除對應圖片；取消編輯則不變更正式檔案。

### 資料儲存

首次啟動會自動建立 `settings.json`。狀態設定及圖片皆保存在程式同層，因此程式所在目錄須具有寫入權限。USB 驅動的診斷日誌則儲存於 `%APPDATA%/PixelCatStatus/logs/`。

打包或分享前，請確認 `status_images/` 內沒有私人照片，並避免上傳個人使用的 `settings.json`。打包會直接複製當前的狀態圖片。

## Project Structure / 專案結構

```text
PixelCatStatus/
├── Windows/
│   ├── PixelCatStatus.exe
│   └── status_images/
├── Source/
│   ├── app.py                  # Main application / 主程式
│   ├── config_store.py         # Settings and image management / 設定與圖片管理
│   ├── status_manager.py       # Status editor / 狀態編輯介面
│   ├── image_processor.py      # Image and GIF processing / 圖片與動畫處理
│   ├── dirty_rects.py          # Partial screen updates / 局部更新
│   ├── win_utils.py            # Windows integration / Windows 系統功能
│   ├── library/                # USB display driver / USB 螢幕驅動
│   ├── status_images/          # Status images / 狀態圖片
│   ├── PixelCatStatus.ico
│   ├── PixelCatStatus.spec
│   ├── requirements.txt
│   ├── run_python.bat
│   └── build_exe.bat
├── .gitignore
├── LICENSE
└── README.md
```

## License / 授權

PixelCatStatus is licensed under the GNU General Public License v3.0 or later (GPL-3.0-or-later). See [LICENSE](LICENSE) for the full license text.

PixelCatStatus 採用 GNU General Public License v3.0 或更新版本（GPL-3.0-or-later）授權，完整條款請參閱 [LICENSE](LICENSE)。

## Acknowledgments / 致謝

This project incorporates USB display communication code from [turing-smart-screen-python](https://github.com/mathoudebine/turing-smart-screen-python/) by Matthieu Houdebine (mathoudebine), licensed under GPL-3.0-or-later. Original copyright and license notices are retained in `Source/library/`; see [library/LICENSE](Source/library/LICENSE).

本專案使用 Matthieu Houdebine（mathoudebine）開發的 [turing-smart-screen-python](https://github.com/mathoudebine/turing-smart-screen-python/) USB 螢幕通訊程式碼，其授權為 GPL-3.0-or-later。原始著作權及授權聲明保留於 `Source/library/`，請參閱 [library/LICENSE](Source/library/LICENSE)。

## Feedback / 問題回報

Bug reports and feature suggestions are welcome through GitHub Issues. Please include your Windows version, USB screen model, and steps to reproduce the problem.

歡迎透過 GitHub Issues 回報問題或提出功能建議，並附上 Windows 版本、副螢幕型號及問題重現步驟。

## Support / 支持開發

If PixelCatStatus makes your day a little easier, you can [buy me a coffee on Ko-fi](https://ko-fi.com/cyu194). Thanks for helping me keep the project going!

如果 PixelCatStatus 讓你的日常更方便，歡迎到 [Ko-fi 請我喝杯咖啡](https://ko-fi.com/cyu194)。謝謝你支持我繼續維護這個專案！

[![Buy me a coffee on Ko-fi / 請我喝杯咖啡](https://img.shields.io/badge/Ko--fi-Buy_me_a_coffee-FF5E5B?logo=kofi&logoColor=white)](https://ko-fi.com/cyu194)
