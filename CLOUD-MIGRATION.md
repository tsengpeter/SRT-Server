# AWS Lightsail 與 k3s 部署手冊

本手冊用於依照現行架構重建或更新雲端 SRT Server。日常推流請看 [手機與 OBS 操作手冊](PHONE-OBS.md)。目前服務已上線，例行查看狀態時可直接跳到第 6 節。

## 1. 環境與連線

| 項目 | 現行設定 |
| --- | --- |
| AWS 平台／區域 | Lightsail，東京 `ap-northeast-1` |
| 主機／k3s Node | `auction-prod-01` |
| Lightsail 固定公網 IPv4 | `13.197.25.86` |
| 主機私有 IPv4 | `172.26.15.235` |
| SRT 網域 | `srt.peterworkuse.stream`，Cloudflare A 紀錄，DNS only |
| SRT 入口 | IPv4 UDP `10080`，轉送至 SRS Pod |
| k3s 工作負載 | namespace `srs-streaming`，Deployment／Service `srs` |
| SRS 映像 | `ossrs/srs:6.0.184` |
| SRT 密碼 | 本機 `.env` 的 `SRT_PASSPHRASE`，雲端 Secret `srs-auth` 的 `passphrase` |
| 監控 | namespace `auction-observability`，Prometheus／Grafana |

手機和 OBS 走公網加密 SRT。SSH 與 Grafana 走 `auction-platform` Zero Trust。SRS 的 HTTP API `1985`、HTTP／HLS `8080`、指標 `9972` 都用 ClusterIP，RTMP `1935` 留在 Pod 內。只需新增 Lightsail 公網 IPv4 UDP `10080` 規則。

現行主機已經有 k3s 和 AuctionPlatform 監控。新主機須先依 [k3s 官方安裝指南](https://docs.k3s.io/quick-start)準備 k3s，並恢復原有的監控與私有管理路由。第 5 節的整合工具需要既有的 Prometheus 和 Grafana。

## 2. 準備 AWS 固定 IP 和管理連線

1. 在 Lightsail 左側 **Networking → Create static IP**，選 Tokyo，將固定 IP 綁定到 `auction-prod-01`。如果主機已綁定，在主機的 **Networking** 頁核對固定 IP 即可。[Lightsail 固定 IP 操作說明](https://docs.aws.amazon.com/lightsail/latest/userguide/lightsail-create-static-ip.html)
2. 管理電腦先連上 Cloudflare One 的 `auction-platform`。Windows PowerShell 切到專案根目錄。管理用 SSH 金鑰和 `known_hosts` 位置可在 [cloud-common.ps1](scripts/cloud-common.ps1) 查看。搬到另一台電腦時，需調整本機路徑，並用可信來源核對主機金鑰。
3. 用下列指令確認節點已就緒，再比對主機私有地址。

   ```powershell
   . .\scripts\cloud-common.ps1
   Invoke-SrsCloud 'hostname; ip -br -4 address; sudo -n k3s kubectl get nodes -o wide'
   ```

   如果換了主機、節點名稱或 IP，先更新 `deploy/k3s/srs.json` 的 `nodeSelector` 和 `hostIP`，以及本機腳本的 SSH／DNS 位址。Cloudflare 的私有路由也需涵蓋新管理 IP。Lightsail 公網 IP 在 AWS 層映射，manifest 的 `hostIP` 填主機網卡上的**私有 IPv4**。

## 3. 部署 SRS

### A. 首次部署或重建

下列兩個步驟用於尚未建立 `srs-auth` 的環境。現有環境更新請看 B。把本機 `.env` 中的 SRT 密碼準備好，輸入時只填密碼本身。新密碼可以使用 10–79 字元的英數字，方便直接填入 SRT URL。

1. 從 PowerShell 開啟互動式 SSH。先核對管理端登入的主機。

   ```powershell
   . .\scripts\cloud-common.ps1
   ssh.exe @CloudSshOptions -t $CloudTarget
   ```

2. 在 Ubuntu SSH 會話內執行以下 **Bash** 區塊。它只在 namespace 缺少時建立 namespace，只在 Secret 缺少時提示輸入。輸入隱藏，密碼由 stdin 傳入 kubectl，且不附加換行。[Kubernetes Secret 建立指令](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_create/kubectl_create_secret_generic/)

   ```bash
   (
     set +x
     set -euo pipefail
     namespace=srs-streaming
     if [ -z "$(sudo -n k3s kubectl get namespace "$namespace" --ignore-not-found -o name)" ]; then
       sudo -n k3s kubectl create namespace "$namespace"
     fi

     if [ -n "$(sudo -n k3s kubectl -n "$namespace" get secret srs-auth --ignore-not-found -o name)" ]; then
       echo 'srs-auth already exists. Keep the current passphrase.'
       exit 0
     fi

     read -r -s -p 'SRT passphrase: ' srt_passphrase
     printf '\n'
     if [ "${#srt_passphrase}" -lt 10 ] || [ "${#srt_passphrase}" -gt 79 ]; then
       echo 'SRT passphrase length must be 10–79.' >&2
       exit 1
     fi
     printf '%s' "$srt_passphrase" |
       sudo -n k3s kubectl -n "$namespace" create secret generic srs-auth --from-file=passphrase=/dev/stdin
     unset srt_passphrase
   )
   ```

3. 用 `exit` 回到 Windows。由**專案根目錄的 PowerShell** 傳送 manifest。先在伺服器做 dry-run，成功後再套用。

   ```powershell
   . .\scripts\cloud-common.ps1
   Get-Content -Raw -LiteralPath .\deploy\k3s\srs.json |
       ssh.exe @CloudSshOptions $CloudTarget 'sudo -n k3s kubectl apply --dry-run=server -f -'
   if ($LASTEXITCODE -ne 0) { throw 'SRS manifest validation failed.' }

   Get-Content -Raw -LiteralPath .\deploy\k3s\srs.json |
       ssh.exe @CloudSshOptions $CloudTarget 'sudo -n k3s kubectl apply -f -'
   if ($LASTEXITCODE -ne 0) { throw 'SRS manifest apply failed.' }

   Invoke-SrsCloud 'sudo -n k3s kubectl -n srs-streaming rollout status deployment/srs --timeout=180s'
   Invoke-SrsCloud 'sudo -n k3s kubectl -n srs-streaming get deploy,pod,svc -o wide'
   ```

   預期 Deployment `1/1`、Pod `Running` 且 `READY 1/1`。manifest 套用 Namespace、ConfigMap `srs-config`、Deployment 和 ClusterIP Service。Deployment 會讀取既有 Secret 的 `passphrase`，以 AES-128 啟用 SRT。`Recreate` 更新時會先停止舊 Pod，釋放同一個 UDP hostPort。

### B. 更新現有部署

1. 在維護時段先備份目前正在使用的 `srs.json` 或保留對應版本。在伺服器確認沒有重要推流。保留現有 `srs-auth`。
2. 重跑上面的 dry-run、apply 和 rollout 檢查。若只有 ConfigMap 或 Secret 改變、Pod 樣板沒有改，原 Pod 可能已通過 rollout 但尚未重新載入配置。這種情況用下面指令重建 SRS Pod。這會暫停收流。

   ```powershell
   . .\scripts\cloud-common.ps1
   Invoke-SrsCloud 'sudo -n k3s kubectl -n srs-streaming rollout restart deployment/srs && sudo -n k3s kubectl -n srs-streaming rollout status deployment/srs --timeout=180s'
   ```

3. 完成後走一次第 6 節的音畫測試。若要換密碼，先排定維護時段，協調 Secret、`.env`、手機和 OBS 一起更新。

## 4. 發布 SRT 公網入口

1. 在 Lightsail 選 **Instances → auction-prod-01 → Networking → Firewall rules → Add rule**。
2. 選 **Custom**，協定 **UDP**，埠填 `10080`。行動網路來源會變動，目前來源為 **Any IPv4 address**（`0.0.0.0/0`）。確認規則列顯示 **UDP 10080**，並保留原有 SSH 及其他入口。從一般網路可發起握手，推流與收流仍須提供相同的 SRT 密碼。[Lightsail 防火牆設定](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-editing-firewall-rules.html)
3. 在更新 DNS 前，用手機的一般網路連 `srt://13.197.25.86:10080`，沿用 [手機手冊](PHONE-OBS.md) 的 Caller、Stream ID 和 Passphrase。首次驗收時，OBS 如尚未能用域名收流，可暫時也把媒體來源的 Host 換成固定 IP。
4. 到 Cloudflare 的 `peterworkuse.stream` → **DNS → Records**，在 `srt` 建立或更新單一 **A** 記錄。值填 `13.197.25.86`，**Proxy status** 設 **DNS only（灰雲）**，**TTL** 設 `300 秒`。同名不留指向其他位址的 A／AAAA／CNAME。其他網域紀錄原樣保留。這條 SRT 使用 UDP，Cloudflare 的一般 HTTP 代理不會轉送此入口。[Cloudflare DNS 代理限制](https://developers.cloudflare.com/dns/proxy-status/limitations/)
5. 現有專案可使用 PowerShell 的 DNS 工具。腳本需要由原 Windows 使用者保存的 `secrets/cloudflare-token.xml`，並預期已存在一筆指向已知 SRT 位址的 A 紀錄。全新 DNS 紀錄請先在 Cloudflare 頁面建立。

   ```powershell
   .\scripts\cloud-dns.ps1
   .\scripts\cloud-dns.ps1 -Apply -Endpoint Public
   Resolve-DnsName -Name srt.peterworkuse.stream -Type A -DnsOnly
   ```

   預期 `13.197.25.86`。若仍顯示私有 IP，對比 Cloudflare 的權威 DNS 和本機 DNS，等待舊 TTL 到期。手機與 OBS 最後改回域名。家用浮動 IP DDNS 已停用。

## 5. 接入 Prometheus 與 Grafana

已有監控時先開 [SRS Private Streaming](http://grafana.peterworkuse.stream:28086/d/srs-private-streaming/srs-private-streaming)。找不到時，在 **Dashboards → AuctionPlatform** 搜尋 `SRS`。管理電腦需連上 Zero Trust。

### 重建監控整合

1. 先確認 SRS Pod Ready。登入 Ubuntu，確認能執行 `python3 -c 'import yaml'`，並檢查 `auction-observability` 中的 Prometheus／Grafana，以及現有資料來源 UID **`auction-prometheus`**。
2. 在監控維護時段，從 Windows PowerShell 傳送並執行既有整合工具。腳本會備份既有 Prometheus ConfigMap、Grafana Dashboard ConfigMap 和 Grafana Deployment，再增量寫入配置。Prometheus 的配置用 `subPath` 掛載時會重建 Pod，保留 TSDB PVC。若 Grafana Deployment 需要新增掛載項目，也會觸發 rollout。

   ```powershell
   . .\scripts\cloud-common.ps1
   Get-Content -Raw -LiteralPath .\deploy\k3s\integrate-monitoring.py |
       ssh.exe @CloudSshOptions $CloudTarget 'python3 -'
   if ($LASTEXITCODE -ne 0) { throw 'Inspect the remote monitoring state and backup before retrying.' }
   ```

3. 確認 Prometheus **Targets** 的 `srs-private` 為 **UP**，擷取 URI 為 `http://srs.srs-streaming.svc.cluster.local:9972/metrics`，間隔 `15s`。在 Grafana 確認資料來源可用，既有儀表板仍在，SRS 新儀表板能讀到以下查詢。[SRS Prometheus Exporter](https://ossrs.io/lts/en-us/docs/v6/doc/exporter)

| 面板 | PromQL |
| --- | --- |
| Exporter 是否在線 | `up{job="srs-private"}`。 `1` 表示 Prometheus 能抓到指標。 |
| 接收／送出碼率 | `rate(srs_receive_bytes_total{job="srs-private"}[2m])*8`、`rate(srs_send_bytes_total{job="srs-private"}[2m])*8` |
| 活躍串流數 | `srs_streams{job="srs-private"}` |
| 客戶端連線數 | `srs_clients{job="srs-private"}` |

無人推流時，串流數與使用量可以是 0。Exporter UP 代表可以抓指標，公網 UDP 與音畫需用第 6 節測試。這些是 SRS 伺服器層級指標，手機到 OBS 的延遲需另量。

## 6. 驗收與故障排查

在管理電腦從專案根目錄檢查 SRS，不必重啟服務：

```powershell
. .\scripts\cloud-common.ps1
Invoke-SrsCloud 'sudo -n k3s kubectl -n srs-streaming get deploy,pod,svc -o wide'
Invoke-SrsCloud 'sudo -n k3s kubectl -n srs-streaming logs deployment/srs --tail=50'
Invoke-SrsCloud 'sudo -n iptables -t nat -S | grep -- "--dport 10080"'
Resolve-DnsName -Name srt.peterworkuse.stream -Type A -DnsOnly
```

目前 k3s 的 CNI 會把 `172.26.15.235:10080/UDP` 轉送到 SRS Pod。上面的 NAT 查詢應顯示 10080 的轉送規則，Pod IP 可能隨重建改變。

再由**未連 Cloudflare One** 的手機直接推流。OBS 開「場景 2」，確認畫面與 SRT 音量，Grafana 的流量、串流數也應有變化。最後停推，確認 OBS 回到等待畫面，再恢復推流驗證重連。這一輪可以在 OBS 預覽完成。

| 現象 | 檢查 |
| --- | --- |
| Pod `Pending` 或就緒失敗 | 先用 `kubectl describe pod` 和 `logs` 查看事件，核對節點選擇器、hostPort 是否被占用、Secret `srs-auth` 是否含 `passphrase`。 |
| 域名不通，固定 IP 正常 | 查 A 紀錄、灰雲和 DNS 快取。 |
| 固定 IP 與域名都不通 | 核對 Lightsail 固定 IP 綁定、IPv4 UDP `10080`、主機 port mapping、SRS Pod 及手機網路。SSH 或 TCP port 檢查通過無法驗證 SRT 的 UDP 握手。 |
| 可到達但握手遭拒 | 核對加密密碼、Caller 及 Stream ID。 |
| Grafana 沒有圖表 | 先查 Prometheus target 的 UP，再查 Grafana 資料來源 UID、`AuctionPlatform` 資料夾及時間範圍。 |

目前已通過 45 秒公網加密音畫與 OBS 待機測試。未提供密碼或密碼錯誤的推流被拒絕。使用者已確認 Android IRL Pro 可推流，尚未量測實際延遲或完成平台長播驗收。由於是單台主機、單 Pod，服務更新和故障時會暫停收流。

## 7. 回復

- **DNS 回私有 SRT**。先確認手機及 OBS 都可透過 Zero Trust 到達 `172.26.15.235`，再執行 `.\scripts\cloud-dns.ps1 -Apply -Endpoint Private`。等私有路徑驗證完成後，移除 Lightsail 的公網 IPv4 UDP `10080` 規則。只改 DNS 不會關閉固定 IP 上的公網入口。
- **SRS 部署回復**。以第 3 節方式重新套用上個可用的 manifest，依需要在維護時段重建 Pod，再做音畫驗收。Deployment rollout 回復不會一併回復 ConfigMap 或 Secret。
- **OBS 回復**。關閉 OBS，先另外備份現況，再把 `secrets/obs-backup/` 中選定的 `scene.json` 恢復至 `%APPDATA%\obs-studio\basic\scenes\無標題.json`。重開後核對 SRT 輸入與待機來源。若備份是舊的本機配置，需確保舊來源服務可用。
- **監控回復**。整合工具每次執行會在主機的 `~/srs-cloud-migration/backup-*/` 留存執行前的 `prometheus.json`、`dashboards.json`、`grafana.json`。首次整合備份位於 `/home/ubuntu/srs-cloud-migration/backup-20261205-032408/`。比對執行時備份與目前配置，回復涉及 SRS 的抓取工作、Dashboard ConfigMap 項目及掛載。保留其他服務後續更新和 Prometheus PVC。
