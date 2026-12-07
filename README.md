# 資料空間整合平台

目前已驗收的 **TTC 中介層＋資料空間工作平台＋local Provider／Consumer Connector** 獨立版本。此 repository 自 2026-12-07 gcloud 部署及已驗收安裝包整理；不會自動部署，亦不修改原 repository。

## 版本與來源

- 舊整合 repository：`dongpo/data-spaces-connectors`，commit `a2a15a4ca633c7646db1298d5e9290448d86afd7`（2026-11-20 部署匯出）。
- 本次：2026-12-07 現行 `/opt/tms-edc` 唯讀快照；每個檔案的部署及整理後 SHA-256 見 [來源清單](provenance/cloud-source-manifest.json)。
- 原 TTC 移交來源未提供可獨立核實的 Git commit；舊整合 commit **不是原 TTC 的上游版本號**。原匯出 archive SHA、去識別差異與來源限制見 [SOURCE_VERSION.json](provenance/SOURCE_VERSION.json)、[原始匯入紀錄](provenance/UPSTREAM_SOURCE_IMPORT.json)。
- Java EDC runtime 為 0.14.1 系列。已保存部署 runtime 的精確校驗碼與獨立 Release 附件；完整上游 Maven 原始碼仍有缺口，見 [建置限制](docs/BUILD.md)。本版可重組已驗收安裝包，不宣稱能從零重編全部 Java runtime。

## 組成

| 目錄 | 內容 |
|---|---|
| `middleware/` | TTC PHP 中介層、基礎 schema、EDC schema、合約／metadata 整合 |
| `demo/` | 資料空間工作平台、三角色權限、接入管理、目錄、HTTPS relay |
| `connectors/provider/` | Provider CLI、來源讀取、metadata、Java 擴充來源、安裝文件 |
| `connectors/consumer/` | Consumer CLI、目錄與申請、資料協商與下載、安裝文件 |
| `scripts/` | 雲端交換驅動及原有工具；部分歷史工具會修改測試資料，勿直接對正式環境執行 |
| `deploy/` | 觀察到的 systemd 設定、私密設定範本與新環境部署步驟 |
| `tools/` | runtime 驗證、安裝包重組及離線驗證 |
| `tests/` | 不接觸雲端的權限測試 |
| `docs/` | 部署、打包、角色操作、驗收結果與限制 |

## 流程

Provider 提交 metadata → 中介層審核發布 → Consumer 查詢並申請 → Provider 確認 → 中介層核准 → Consumer 使用合約取用。

資料路徑：TMS API／本機 JSON → local Provider → gcloud HTTPS relay → local Consumer。Provider 必須在線。平台不是資料本體上傳儲存區。

終止後拒絕舊合約與舊 EDR；重新授權須新申請與新合約。此為固定 TMS 技術規格 demo，尚非通用商品／任意第三方 EDC 聯邦互通產品。

## 開始與驗證

```sh
python3 tools/validate.py
python3 -m unittest discover -s tests -v
# 從本 repository 的 Release 下載 runtime-bundle.tar.gz 後：
python3 tools/package_connectors.py /path/to/runtime-bundle.tar.gz
```

產物位於 `dist/`；只含程式、範例和 README，不含機器設定、Cookie 或私鑰。

- [部署與回復](docs/DEPLOYMENT.md)
- [建置及打包](docs/BUILD.md)
- [Provider 完整操作](connectors/provider/README.txt)
- [Consumer 完整操作](connectors/consumer/README.txt)
- [角色 demo 步驟](docs/LOCAL_DEMO.txt)
- [實測結果與重跑方式](docs/TESTING.md)

## 認證與原部署差異

不包含帳號密碼、登入密碼雜湊、TMS Cookie、私鑰、資料庫內容、EDR／session、機器設定或運行日誌。部署者必須自行建立設定。原 TTC 部分硬編碼認證邏輯沿用舊 repository 的去識別版本；這些整理差異有列在 provenance，未套用目前 gcloud 服務。

此 repository 不新增授權聲明；TTC 移交程式、EDC 與所含第三方程式庫各依原權利與授權。原 TTC 移交來源與使用授權應由專案持有人確認，參見 `MIDDLEWARE_CHANGES.md` 的歷史紀錄。
