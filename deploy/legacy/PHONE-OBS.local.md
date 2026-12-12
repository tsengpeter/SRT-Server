# 舊本機架構操作（僅供回復參考，已切換雲端）

流程：手機行動網路 → srt.peterworkuse.stream → 家中 SRS → 家中 OBS → Twitch 或 YouTube。

## 手機端

使用支援 SRT 的推流 App，設定：

- Host：srt.peterworkuse.stream
- Port：10080
- Mode：Caller
- Stream ID：#!::r=live/livestream,m=publish
- Passphrase：專案 .env 中的 SRT_PASSPHRASE
- Encryption key length：16 bytes（AES-128）
- 影音格式：MPEG-TS，H.264 + AAC

若 App 只提供 URL 欄位：

```text
srt://srt.peterworkuse.stream:10080?mode=caller&passphrase=<SRT_PASSPHRASE>&pbkeylen=16&streamid=#!::r=live/livestream,m=publish
```

把密碼佔位符換成 .env 的實際值。欄位名稱及延遲單位依 App 而異。

## 家中 OBS

OBS 與 SRS 在同一台電腦時，使用本機 HTTP-FLV 接收 SRS 轉出的影像，手機仍使用加密 SRT 回傳。這不是 OBS 對直播平台的串流網址。

已在現有「無標題」場景群組的「場景 2」設定：

- 「SRT」媒體來源：取消本機檔案，輸入 `http://127.0.0.1:8080/live/livestream.flv`。
- 網路緩衝：0 MB（僅本機接收）；重新連線延遲：2 秒。
- FFmpeg 選項：`rw_timeout=5000000`（網路讀取逾時 5 秒）。
- 勾選「播放結束時不顯示任何內容」；不勾選「非使用狀態時關閉檔案」。
- 手機影像等比例縮放到目前 3840×2160 畫布，並鎖定位置。
- 下層「手機訊號待機畫面」使用 `obs/standby.html`，本機載入、1920×1080，等比例符合畫布；不依賴外部網站。

手機斷線時不要停止 OBS 串流。媒體來源逾時清空後露出待機畫面，來源恢復後覆蓋底圖。這不是獨立的畫面凍結偵測器；若手機仍持續傳送凍結畫面或只傳音訊，不能保證偵測。

原有其他場景、Twitch／YouTube 帳號、輸出編碼與桌面／麥克風音訊設定保留。桌面音訊仍會混入電腦播放的聲音，手機直播前請依需求靜音。既有輸出為 3840×2160、30 FPS、3700 kbps；平台畫質與頻寬尚未進行直播驗收。

舊版的本機測試訊號腳本已移除。現行手機推流與 OBS 設定見 [PHONE-OBS.md](../../PHONE-OBS.md)。
場景備份位於本機 `secrets/obs-backup/`（已排除版本控制），請勿公開其中的既有使用者設定。

## 外網入口（尚待設定／驗證）

- 路由器管理位址：192.168.1.1。
- 家中 Windows IP：192.168.1.104；建議設定 DHCP 固定租約。
- 路由器轉送：外部 UDP 10080 → 192.168.1.104 的 UDP 10080。
- Windows 的 SRS-SRT-UDP 規則目前僅允許 LocalSubnet；外部來源仍需明確放行。
- RTMP 1935 和 API 1985 不需要公開到網際網路。
- 安全調整後，RTMP 1935、HTTP-FLV 8080、API 1985 均僅監聽 127.0.0.1；本機 OBS 接收網址維持不變。
- 需核對路由器 WAN IPv4 與 DDNS 的公網 IPv4；若不一致，應先確認雙重 NAT 或 ISP CGNAT。

## 實際驗收

2026-09-13 本機已驗證加密 SRT 測試源 → SRS → OBS 的畫面與音訊電平，以及停止後露出待機畫面、自動重連。OBS 日誌確認 HTTP-FLV 於 13:13:13 接收成功、13:14:22 進入重連。測試全程未啟動公開串流或錄影。

注意：雖設定 5 秒網路讀取逾時，實測停止推流後仍有數十秒的殘留播放／清空延遲；這不等於 5 秒內切換待機的保證，也尚未完成手機實際延遲及直播平台不中斷驗收。若需要固定秒數內切換，須另加訊號監測，不能只依靠這個逾時參數。

1. 手機關閉 Wi-Fi，以行動網路連到上述 SRT 位址。
2. 確認家中 OBS 同時收到畫面及聲音。
3. 先使用本機錄影測試；測試直播平台時需由使用者開始測試直播。
4. 手機暫停回傳約 10 秒，确认 OBS 持續輸出，再恢復手機回傳，檢查畫面、聲音是否恢復。
5. 再測一次較長斷線，確認沒有停留在凍結畫面。

舊本機 DDNS 排程已停用。此文件僅供本機回復參考，現行 SRT 網域指向 AWS 固定 IP。

OBS 官方說明：https://obsproject.com/kb/srt-protocol-streaming-guide
媒體來源：https://obsproject.com/kb/media-sources
逾時參數：https://www.ffmpeg.org/ffmpeg-protocols.html
