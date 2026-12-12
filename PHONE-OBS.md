# 手機 SRT 推流與 OBS 收流

手機 → AWS Lightsail 上的 SRS → Windows OBS → Twitch／YouTube。手機與 OBS 都可以從一般網路連入加密 SRT。Cloudflare One 用於 SSH 和內部 Grafana 管理。

## 1. 準備連線資訊

| 欄位 | 值 |
| --- | --- |
| SRT URL | `srt://srt.peterworkuse.stream:10080` |
| 公網固定 IPv4，供 DNS 排查 | `13.197.25.86` |
| 連接埠及傳輸協定 | UDP `10080` |
| 手機模式 | Caller／Push |
| 手機 Stream ID | `#!::r=live/livestream,m=publish` |
| OBS 模式 | Caller |
| OBS Stream ID | `#!::r=live/livestream,m=request` |
| Passphrase | 專案根目錄 `.env` 內 `SRT_PASSPHRASE=` 後面的值，手機、OBS、雲端三者必須相同 |
| 加密 | AES-128，Key Length `16` bytes |

Stream ID 欄位要保留開頭的 `#!::`。SRT 密碼只需填進自己的 App 或 OBS；含密碼的 URL、`.env` 和 OBS 場景備份要當作憑證保管。

## 2. 設定 Android IRL Pro

1. 從 [IRL Pro 官方網站](https://irlpro.app/)連到 Google Play 安裝。開啟 App，在主畫面點齒輪，進入 **Settings → Connections → New connection**。
2. **Name** 可填 `AWS SRT`。在 **URL** 貼上 `srt://srt.peterworkuse.stream:10080`，再檢查出現的 SRT 欄位。
3. **SRT sender mode** 選 **Caller**。**Streamid** 填 `#!::r=live/livestream,m=publish`。在 **Passphrase** 欄位填入專案密碼，若有 **Key length／PBKeyLen**，選 **AES-128／16**。欄位與版本有關。若找不到加密欄位，先確認該版本能傳送 SRT passphrase。連線類型使用 `srt://`。
4. **Latency** 先填 `2000 ms`，MaxBW 維持預設。儲存並勾選 `AWS SRT`。
5. 設定 **Video** 為 H.264／AVC、720p、30 FPS、2500 kbps。**Audio** 使用 AAC、128 kbps，若 App 提供對應選項。
6. 回攝影機畫面，按播放按鈕，再按 **Start broadcast**。

手機如果提供 SRT Payload Size，可用 `1128 bytes` 作為排查用的測試值。這個值已在 Windows FFmpeg 測通，IRL Pro 實機所用的封包大小未確認。手機推流穩定時可以沿用現有預設。

## 3. 設定 Windows OBS

目前使用場景集合「無標題」的「場景 2」。OBS 的「設定 → 串流」放 Twitch／YouTube 的直播輸出設定。下面的 SRT 位址填在場景的「媒體來源」。

1. 到「場景 2 → 來源」，新增或打開名為「SRT」的**媒體來源**。
2. 取消「本機檔案」，在「輸入」貼上下列單行網址。將 `<SRT_PASSPHRASE>` 換成 `.env` 裡的實際密碼，包含角括號一起替換。

   ```text
   srt://srt.peterworkuse.stream:10080?mode=caller&connect_timeout=5000&latency=800000&pkt_size=1128&passphrase=<SRT_PASSPHRASE>&pbkeylen=16&streamid=#!::r=live/livestream,m=request
   ```

3. 重連間隔設 `2` 秒，網路緩衝設 `0 MB`，勾選「播放結束時不顯示任何內容」或同義選項。維持「非作用中時關閉檔案」關閉。進階 FFmpeg 選項可填 `rw_timeout=5000000`。目前輸入格式由 OBS 自動識別。手動指定時使用 `mpegts`。[OBS 的 SRT 收流設定](https://obsproject.com/kb/srt-protocol-streaming-guide)
4. 新增「瀏覽器」來源，勾選本機檔案，選擇專案的 [obs/standby.html](obs/standby.html)，寬 `1920`、高 `1080`。把它放在「SRT」來源下方，名稱可設為「手機訊號待機畫面」。若搬移專案資料夾，重新選取這個 HTML 路徑。
5. 確認 SRT 來源可見，並在音效混音器確認「SRT」未靜音。手機推流時檢查預覽和音量表。

如果已有現成的「無標題」場景集合與唯一的「SRT」媒體來源，可以先關閉 OBS，再在專案根目錄執行：

```powershell
.\scripts\configure-cloud-obs.ps1
```

腳本會備份場景到 `secrets/obs-backup/`，更新輸入網址與重連參數。首次建立的場景或待機來源請用上面的手動步驟。

## 4. 驗收與開播

1. 手機關閉 Cloudflare One，用 4G／5G 推到域名。OBS 開在「場景 2」，先觀察預覽與「SRT」音量表。
2. 手機停止推流，等 OBS 自動顯示「等待手機訊號」。重新推流後確認畫面、音量都恢復，並記錄恢復所需時間。2 秒是重連間隔，切回待機仍要等收流逾時及剩餘緩衝清空。
3. 要公開直播時，在 OBS 確認 Twitch／YouTube 的輸出帳號、場景和混音，再按「開始串流」。手機暫時斷線時讓 OBS 繼續輸出待機畫面。單純畫面凍結或只剩音訊時，待機畫面可能不會出現。

## 5. 常見問題

| 現象 | 檢查順序 |
| --- | --- |
| 手機提示無法連線 | 檢查 URL、Caller、Stream ID 和密碼。可暫改 `srt://13.197.25.86:10080`。固定 IP 可連而域名不可連時，先查 DNS。 |
| 已連線，OBS 還在待機 | 檢查手機是 `m=publish`、OBS 是 `m=request`，兩邊都使用 `live/livestream`。核對來源可見、OBS 預覽位於「場景 2」，再用 Grafana 確認伺服器有接收流量。 |
| 有畫面，沒有聲音 | 檢查 Android 麥克風權限、推流 App 音訊未靜音、OBS 的 SRT 音量表與靜音狀態。 |
| 手機到 OBS 延遲大 | 用手機拍碼錶，用肉眼比對現場碼錶和 OBS。手機 `2000 ms` 與 OBS `800 ms` 作用在兩段 SRT 連線，另有編解碼耗時。手機先試 `1200 ms`，每次改完重新推流；畫面或聲音不穩時調回 `1500–2000 ms`。 |
| OBS 快、平台播出慢 | 比較 OBS 預覽與直播網頁，檢查平台播放緩衝及延遲模式。 |

OBS／FFmpeg 的 URL 使用微秒，所以 `latency=800000` 是 `800 ms`，`connect_timeout=5000` 則依 FFmpeg 定義使用毫秒。手機 App 以介面顯示的單位為準。[FFmpeg 的 SRT 參數](https://ffmpeg.org/ffmpeg-protocols.html#srt)

目前已確認公網加密 SRT、OBS 音畫及測試斷訊後回到待機。使用者已確認 Android IRL Pro 推流成功。Android 斷線重連、實際延遲與平台長播仍待驗收。部署與監控見 [CLOUD-MIGRATION.md](CLOUD-MIGRATION.md)。
