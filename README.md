<h1 align="center"><img src=".github/pixelcat.png" width="38" height="38" alt=""> PixelCatStatus</h1>

<p align="center">
  <strong>點一下「休息中」，桌上的 USB 小螢幕就會換成一隻打盹的像素貓。</strong><br>
  Pick a status in the Windows app. Your USB display shows a pixel cat, your message, and a live clock.
</p>

<p align="center">
  <strong><a href="https://github.com/s930170280227-lab/PixelCatStatus/archive/refs/heads/main.zip">下載視窗版 ZIP · Download for Windows</a></strong>
  · <a href="https://github.com/s930170280227-lab/PixelCatStatusTray">看系統匣版 · Tray edition</a>
  · <a href="Source/">原始碼 · Source</a>
</p>

| 工作中 · Working | 休息中 · On a break | 已下班 · Off duty |
| :---: | :---: | :---: |
| ![戴眼鏡的貓在打字](Windows/status_images/工作中.png) | ![貓在沙發上打盹](Windows/status_images/休息中.png) | ![貓窩在懶骨頭上玩遊戲](Windows/status_images/已下班.png) |

## 開始使用 · Quick start

**Windows 10 / 11** · **Turing Smart Screen 3.5 吋** · 480 × 320 橫向（`USB35INCHIPSV2`）

1. 接上 USB 副螢幕，把 ZIP 解壓縮到可寫入的資料夾。
2. 開啟 `Windows/PixelCatStatus.exe`，保留旁邊的 `status_images/` 資料夾。無須安裝 Python。
3. 在主視窗點選「工作中」或「休息中」。副螢幕會換上對應的圖片和文字，並顯示日期與時間。

主視窗收起後，仍可在系統匣圖示按右鍵，選 **切換狀態** 或 **開啟控制視窗**。

Connect the display, extract the ZIP to a writable folder, and run `Windows/PixelCatStatus.exe`. Keep `status_images/` beside it. No Python installation is needed.

Click a status in the main window to update the display. You can also switch from the tray menu. The interface is in Traditional Chinese.

## 換成自己的圖片 · Make it yours

內建九張像素貓插圖。想加個「午餐中」？打開 **管理狀態**，新增狀態、輸入要顯示的文字，從檔案總管拖入 PNG、JPEG 或動態 GIF，預覽後按 **儲存並套用**。

Choose one of nine pixel cats or add your own “Out for lunch” status. Open **管理狀態** (Manage statuses), add a status, enter your message, and drag in a PNG, JPEG, or animated GIF. Preview it and click **儲存並套用** (Save and apply).

<details>
<summary>備份與分享 · Backups and sharing</summary>

搬到另一台電腦時，請一起複製執行檔、`settings.json` 和 `status_images/`。刪除狀態也會刪除該狀態的圖片。分享前請移除個人設定與私人圖片。

To move your setup, copy the EXE, `settings.json`, and `status_images/` together. Deleting a status removes its image. Exclude personal settings and private images before sharing.

USB 診斷記錄 · USB logs — `%APPDATA%/PixelCatStatus/logs/`

</details>

<details>
<summary>從原始碼執行與建置 · Run and build from source</summary>

使用 Python 3.11 和 Tkinter，在 `Source/` 開啟 PowerShell。<br>
With Python 3.11 and Tkinter, open PowerShell in `Source/`.

```powershell
python -m pip install -r requirements.txt
python app.py
```

若要自行產生 Windows 執行檔，請先備份現有的 `dist/`。<br>
To build the Windows executable, back up any previous output in `dist/` first.

```powershell
python -m pip install -r requirements.txt "pyinstaller>=6,<7"
python -m PyInstaller --noconfirm --clean PixelCatStatus.spec
```

建置結果 · Output — `Source/dist/PixelCatStatus.exe` + `status_images/`

</details>

---

USB 螢幕通訊程式碼來自 Matthieu Houdebine 的 [turing-smart-screen-python](https://github.com/mathoudebine/turing-smart-screen-python/) · [USB driver license](Source/library/LICENSE)

[問題回報 · Issues](https://github.com/s930170280227-lab/PixelCatStatus/issues) · [GPL-3.0-or-later](LICENSE) · [請我喝杯咖啡 · Ko-fi](https://ko-fi.com/cyu194)
