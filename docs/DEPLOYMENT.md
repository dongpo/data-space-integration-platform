# 新環境部署與回復

本次整理**沒有對現行 gcloud 執行部署、重啟或資料修改**。下列是供新隔離 VM 使用的操作文件；尚未以全新 VM 完整重建驗收。不要直接執行 `deploy/legacy/install-vm.sh`：它保留歷史固定 fixture 與過期自動關機排程，僅供追溯。

## 1. 準備新的 VM

Linux、Python 3.10+、Java 17+、OpenSSL、Docker、Caddy。將本 repository 放在 `/opt/tms-edc`，建立服務帳號 `tmsedc`。來源中的絕對路徑沿用部署快照，其他根目錄需自行調整。

從本專案 Release 下載 `runtime-bundle.tar.gz`，依 `SOURCE_VERSION.json` 和 `runtime-sha256.json` 核對。
解壓到私人暫存目錄，將 `cloud/control-plane/control-plane-0.1.0.jar` 放到 `/opt/tms-edc/control-plane/target/`，資料平面同理放到 `data-plane/target/`。local JAR 由打包工具處理。

## 2. 網域與私密設定

這是部署快照，程式仍有原 demo 的網域、port 及固定商品模板。新環境部署前，以 `rg '104\.199\.194\.198|sslip\.io' demo scripts connectors config` 列出來源地址，將平台／gateway 網域一致替換為新的部署網域（含 client_id 的 did:web 主機）。不要只改 Caddy。

建立未納管的 `secrets/runtime.env`，參考 `deploy/runtime.env.example`。生成新的 management API key，將相同值填入 `config/provider.properties`、`config/consumer.properties` 的 `web.http.management.auth.key`，並透過 systemd EnvironmentFile 提供給 Python 驅動。不要沿用目前運行服務的值。配置範本中的占位字串不是可用認證。

TMS 上游 Cookie 由合法來源提供者取得，放入 `secrets/tms-cookie.txt`；只有雲端內部 Provider 使用此檔。local Provider 另依 source.json 設定自己的來源。Cookie 不在 Release 或 Git 內。

## 3. 資料庫與 PHP

建立 Docker network `tms-ttc-test`，MySQL 8 容器 `ttc-demo-mysql`，schema `ttcdb`，用新的私密 DB 密碼。`scripts/cloud-middleware-start.sh` 保存了容器、私密金鑰生成、localhost:8088 綁定的實際配置；初次部署應以 `middleware/schema-current.sql` 取代其中的舊 schema-only + edc-schema 初始化匯入。

`schema-current.sql` 是本次唯讀匯出的結構，沒有資料列；不可直接當作現有資料庫的 migration。既有資料庫升級必須先比較結構與備份，避免執行含 DROP TABLE 的完整結構匯入。

```sh
docker build -t ttc-middleware:demo middleware
# 在新環境建立 DB、載入 schema 並啟動 PHP 後：
docker cp demo/consumer_admin.php ttc-demo-php:/tmp/consumer-admin.php
docker cp demo/metadata.php ttc-demo-php:/tmp/metadata.php
```

PHP image 也必須含 `middleware/source/integration/index.php` 與 `metadata.php`。對已存在的容器只重建 image 不會更新正在運行的程式；新 VM 用重建後 image 建立容器。

整合 schema 的 runtime 補建入口是 `demo/metadata.php::mdinit()` 與 `demo/consumer_admin.php`；三方審核欄位的演進保存在檔案內。用 `catalog_list` 觸發必要的初始化，而不是複製正式資料庫資料。

固定 TMS demo 需組織、商品 #101、版本 #201，以及雲端預設機器 #11/#22。`middleware/seed-test.php` 是歷史隔離 fixture，使用前必須審閱並只在空白 DB 執行；它會預建測試合約 #401。新三方流程應在隔離 DB 停用該舊 fixture 合約，再由正常申請流程建立新合約，不能把預建合約當作三方驗收。不要把它套到現行服務。

## 4. 認證、角色與服務

建立新的 `secrets/platform/` 金鑰及 `secrets/signing-key.pem`、`signing-cert.pem`（生成方式見歷史啟動腳本），不要從其他機器複製 Consumer 私鑰。

```sh
python3 tools/bootstrap_platform_account.py /opt/tms-edc/auth/workbench-users.json admin
```

這只建立新環境的中介層登入；Provider／Consumer 接入後再用管理頁核發綁定機器的帳號。新環境不能直接使用驗收文件的舊機器編號或帳號。

複製 `deploy/systemd/` 的六個 service 與 role-auth drop-in 到 systemd。對引用 Python 交換驅動的 service（平台及 demo-status），加上：

```ini
[Service]
EnvironmentFile=/opt/tms-edc/secrets/runtime.env
```

確保 `tmsedc` 可讀取必要金鑰及 runtime，並可寫入 `logs/`；平台可寫入 `auth/`。管理平台使用 `docker exec` 呼叫 PHP，權限與現行 root service 設計一致，需要在正式化時另外收斂。

服務順序：DB/PHP → EDC provider/consumer → data plane → consumer gateway（8083）→ role platform（8082）。確認各 service 的 readiness 後再啟動下一層。

以 `deploy/Caddyfile.example` 配置 HTTPS，開放必要的 443；管理 API、DB 與 EDC 內部端口不要對外暴露。現行 Caddy 的其他網站與基本認證雜湊沒有複製進本專案。

## 5. 驗收與回復

先測 `/login`、各角色登入、local 身分驗證、來源測試，再依 `TESTING.md` 完整跑新 metadata、三方授權、下載、終止拒絕及新合約。

任何既有環境部署前，另外保存原程式、systemd/Caddy 設定、私密設定及 DB 備份到受保護位置，記錄 Git commit 與 runtime SHA。失敗時只還原相容版本；DB schema 若有變更須規劃對應還原，不可只退回程式。此文件不授權對目前 gcloud 執行任何上述變更。
