# SRT 雲端遷移專案（SRS 6）

SRS 部署於 AWS Lightsail `auction-prod-01` 的 k3s，OBS 留在 Windows。手機與 OBS 可直接連到 `srt.peterworkuse.stream:10080` 使用加密 SRT。雲端 SSH 管理使用 `auction-platform` Zero Trust。

- [手機與 OBS 操作手冊](PHONE-OBS.md)涵蓋 IRL Pro 推流、OBS 收流、待機畫面、延遲與開播驗收。
- [AWS Lightsail 與 k3s 部署手冊](CLOUD-MIGRATION.md)涵蓋固定 IP、SRS 與加密密碼、公網防火牆、Cloudflare DNS、Grafana、服務驗收與回復。

## 維護工具

| 腳本 | 用途 |
| --- | --- |
| [cloud-dns.ps1](scripts/cloud-dns.ps1) | 查詢 Cloudflare 的 SRT DNS 紀錄。要切換位址時，使用 `-Apply -Endpoint Public` 或 `-Apply -Endpoint Private`。 |
| [configure-cloud-obs.ps1](scripts/configure-cloud-obs.ps1) | 關閉 OBS 後執行，備份場景並設定雲端 SRT 媒體來源。 |
| [cloud-common.ps1](scripts/cloud-common.ps1) | 提供共用的 SSH 與 SRT 密碼讀取函式。 |

雲端配置在 [deploy/k3s/srs.json](deploy/k3s/srs.json)，監控整合工具在 [deploy/k3s/integrate-monitoring.py](deploy/k3s/integrate-monitoring.py)。SRT 密碼保存在本機 `.env`，雲端由 Kubernetes Secret 提供。

本機 SRS 的 [Docker Compose](docker-compose.yaml) 與 [SRS 設定](conf/srs.conf) 供回復使用。家用 IP 的 DDNS 排程已停用，雲端 SRT 網域使用 AWS 固定 IP。
