# 測試與驗收

## 歷史實機證據：2026-12-07

Provider #100049 與 Consumer #100060 使用同一台 Mac mini 的不同 Connector 程序，經 gcloud HTTPS relay 交換。

| 操作 | 瀏覽器驗收結果 |
|---|---|
| Provider metadata 提交 | 頁面無提交按鈕；使用既有 CLI 提交 metadata #13 |
| 中介層核准發布 | 實際點擊，approved |
| Consumer 申請、Provider 確認、中介層核准 | 申請 #20 → 合約 #100074 |
| 實際下載 | 30 筆，MATCHED，來源及收件 SHA 相同 |
| 瀏覽器終止 | #100074 失效；pull 403，舊合約 fetch 拒絕 |
| 新申請與核准 | 申請 #21 → #100075 |
| 新合約下載 | 30 筆，MATCHED；舊權杖仍 403 |

這些是先前實測結果，不表示匯入 repository 時再次修改合約或跑正式流程。當時合約有期限，不應假設現在仍有效。

## 本次離線檢查

```sh
python3 tools/validate.py
python3 -m unittest discover -s tests -v
python3 tools/package_connectors.py /path/to/runtime-bundle.tar.gz
```

還須確認 ZIP 除文件、manifest 外程式及 runtime 與原安裝包逐檔相同。這些不需要 DB、gcloud 或登入憑證。

## 新環境完整驗收

依 `LOCAL_DEMO.txt` 操作，以新環境分配的機器及合約編號替換歷史編號。不要對正式服務執行 `scripts/test_live_tms_exchange.py`、`test_ttc_exchange.py` 或舊部署腳本：這些歷史測試會重設或撤銷固定示範合約。

1. 各機器 identity；Provider test-source。
2. 新 metadata 版本 pending 時目錄不可見，審核後可見。
3. Consumer 申請；Provider 確認前中介層不得核准。
4. 核准後等 Provider 顯示 `Published approved TMS contract`，再 fetch 與 pull。
5. 核對雙方 SHA、筆數、MATCHED。
6. 中介層終止；舊 pull 403、舊 fetch 拒絕。
7. 新申請、確認、核准、新 fetch 成功；重用舊權杖仍拒絕。

已知限制：尚未做兩台實體主機完整驗收、任意商品 schema、正式聯邦身分、負載／故障恢復／安全稽核驗收。Provider 每約三秒同步新合約，核准後立即 fetch 可能尚未看到商品。
