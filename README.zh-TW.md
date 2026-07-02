本專案由 AI 協助開發。

[English](README.md) | 繁體中文

# PhotoGuru

一個快速、以鍵盤操作為主的**選片**（photo culling）工具，專為你已經拍下的照片而生。
指向一個裝著上千張照片的資料夾，快速汰選出一小批精華，然後把留下的照片匯出——
或是把淘汰的照片清掉。

- **起始畫面** — 你的資料夾即是一個個選片專案，並顯示各自的進度。
- **格狀模式** — 帶有判定標記的縮圖總覽。用點選 / shift / ⌘ / 拖曳框選，
  一個按鍵就能批次判定整批照片，也能依判定結果篩選檢視。
- **專注模式** — 一次一張大圖，方向鍵節奏式操作，隨時可復原。
  在格狀模式對任一縮圖按兩下即可進入；按 `Esc` 返回格狀模式。
- **匯出** — 在「保留」檢視：**拷貝到…** 任一資料夾；在「刪除」檢視：
  **移到資料夾…** 或 **丟到垃圾桶**（會先確認）。

## 唯一鐵則

**選片過程絕不動到你的照片檔案。** 判定結果只存在 PhotoGuru 自己的資料庫裡。
只有在你明確使用匯出動作時檔案才會移動——而且目的地資料夾裡的檔案永遠不會被
覆寫（檔名衝突時會加上 Finder 式的「(1)」後綴）。「拷貝」完全不動原始檔案；
「丟到垃圾桶」使用系統垃圾桶，隨時可以救回來。

## 安裝與執行

需要 [uv](https://docs.astral.sh/uv/)（它會幫你管理 Python 與所有相依套件）：

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh   # macOS/Linux
```

接著：

```bash
git clone <this-repo> && cd photoguru

# 開啟應用程式（原生桌面視窗，從專案選擇畫面開始）
uv run python main.py

# 選用：直接預先開啟某個資料夾
uv run python main.py /path/to/your/photos

# 網頁模式：只跑本機伺服器，用瀏覽器開啟印出的網址
uv run python main.py --web
```

開發與測試皆在 macOS 上進行。Windows 理論上可行（pywebview 使用 WebView2），
但目前尚未測試。

## 鍵盤操作（預設）

專注模式下的按鍵——在格狀模式中則作用於目前選取的照片：

| 按鍵          | 動作                        |
|---------------|-----------------------------|
| `→`（右鍵）   | 保留（KEEP）並前進          |
| `←`（左鍵）   | 刪除（DELETE）並前進        |
| `↓` / `Space` | 略過（維持未定）並前進      |
| `↑`           | 回到上一張（不改變判定）    |
| `z` / `Cmd+Z` | 復原上一個判定              |

## 快捷鍵設定

鍵位設定檔位於 `~/.photoguru/config.json`。修改後重新啟動應用程式即可生效。
前端啟動時會讀取 `/api/config` 並動態綁定按鍵。

自訂設定範例：

```json
{
  "keymap": {
    "keep":   ["k", "ArrowRight"],
    "delete": ["d", "ArrowLeft"],
    "skip":   ["s", "ArrowDown", " "],
    "prev":   ["ArrowUp"],
    "undo":   ["z"]
  }
}
```

按鍵名稱依照瀏覽器 `KeyboardEvent.key` 的值：
`ArrowRight`、`ArrowLeft`、`ArrowDown`、`ArrowUp`、`" "`（空白鍵），
或單一字元如 `"k"`。

## 資料存放位置

所有資料都放在 `~/.photoguru/` 底下；你的照片資料夾只會被讀取，絕不寫入
（見上方的唯一鐵則）。

- **照片庫**：每個照片資料夾對應一個 SQLite 檔，位於 `~/.photoguru/libraries/`
- **最近的專案**：`~/.photoguru/recents.json`
- **縮圖快取**：`~/.photoguru/thumbs/`（以檔案雜湊值為鍵，永不過期失準）
- **設定檔**：`~/.photoguru/config.json`

## 開發

```bash
uv run python -m pytest    # 測試
uv run pyright             # 型別檢查
```

## 授權

MIT — 見 [LICENSE](LICENSE)。
