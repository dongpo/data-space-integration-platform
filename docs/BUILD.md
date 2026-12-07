# 建置與打包

## 能重現的範圍

Release 的 `runtime-bundle.tar.gz` 保存 gcloud 控制／資料平面以及已驗收 local Connector 的原 Java JAR。每個 JAR 的 SHA-256 位於 `provenance/runtime-sha256.json`，bundle 校驗碼位於 `SOURCE_VERSION.json`。

`python3 tools/package_connectors.py runtime-bundle.tar.gz` 會先逐一核對，再以本 repository 的 CLI、範例、README、Java 擴充來源重組安裝包。ZIP 固定時間與排序、生成 manifest 和 SHA256SUMS。機器設定及認證不會打包。

## Java 原始碼缺口（不可忽略）

部署 VM 沒有父 Maven POM 或完整六模組原始專案。JAR 中找到的六個模組 POM 已原樣保存到 `provenance/recovered-maven/`，它們是來源證據，不是可直接執行的完整建置專案。

已保存可取得的 `TtcPolicyExtension.java` 與 `LocalLoopbackExtension.java`。尚缺原始 `SecretBootstrapExtension.java`、`TtcClient.java`、`TtcDataPlaneExtension.java` 及父建置設定。因此本次不宣稱從零重編 runtime，也不以反編譯或猜測內容冒充原始碼。

取得原六模組建置工作區後，應補入來源、固定 EDC 0.14.1 相依版本，使用 clean build，檢查 service loader 與政策擴充，再重新做資料交換及撤銷驗收。目前先以 hash-pinned runtime 維持已驗收產物可取得、可部署與可重新打包。

新安裝包的程式與 runtime 沿用已驗收內容；文件名稱與來源連結可獨立維護。既有雲端頁面下載連結仍指向舊 Release，依使用者要求，本次沒有改運行中的頁面或舊 repository。
