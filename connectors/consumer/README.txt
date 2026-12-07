# Consumer Connector：下載與操作說明

文件更新：2026-11-29，local 完整瀏覽器驗收後更新。此次僅更新 README 與對應校驗碼，程式、啟動捷徑及介面皆未修改。已有安裝者可只更新 README，保留原設定與私鑰，不必重新安裝或 init。

local Connector 完整 demo 操作流程
驗收日期：2026-11-29（台灣時間）

一、此次驗收結果
使用 GitHub connector-v2026.11.29-three-role-preview 安裝包，核對 SHA256。
在同一台 Mac 的兩份隔離安裝執行 local Provider 與 local Consumer，經 gcloud HTTPS relay 交換；不是兩台實體電腦的驗收。
測試 Provider #100055、Consumer #100056、metadata #10。
Chrome 實際操作 Consumer 申請 #14 → Provider 確認 → 中介層核准，建立合約 #100068。
Consumer fetch 與 pull 成功：30 筆、17617 bytes、audit=MATCHED，來源與收件 SHA256 相同。
Chrome 終止 #100068 後：pull 回應 HTTP 403，fetch 舊合約回報 expired or revoked。
Chrome 再次申請 #15 → Provider 確認 → 中介層核准，建立新合約 #100069。
新合約 fetch 成功：30 筆、audit=MATCHED，來源與收件 SHA256 相同；重用舊下載權杖仍為 HTTP 403。
驗收後已終止兩份測試合約、停用測試機器、撤下測試 metadata、停止測試 runtime。請不要拿上述測試編號操作自己的 Connector。
本次沒有修改介面或其他功能，沒有操作使用者原有 Connector 的身分與合約。

二、準備安裝與身分（已有設定者跳至第三節）
下載：
https://github.com/dongpo/data-spaces-connectors/releases/tag/connector-v2026.11.29-three-role-preview
Provider 下載 provider-connector.zip；Consumer 下載 consumer-connector.zip。各自在自己的機器解壓縮，依本文件後半部的環境安裝說明安裝 Python 3.10+、Java 17+、OpenSSL。
用 python3 --version、java -version、openssl version 確認；Java 未安裝不能只設定 JAVA_HOME。
macOS 可安裝 Temurin JDK 17 的 .pkg，安裝後新開終端機設定：
    export JAVA_HOME="$(/usr/libexec/java_home -v 17)"
    export PATH="$JAVA_HOME/bin:$PATH"
每個命令都先進入對應的解壓縮資料夾。

全新 Provider：
    python3 provider.py init --name "我的 local Provider"
全新 Consumer：
    python3 connector.py init --name "我的 local Consumer"
雙方各自將 enrollment.json 交給中介層管理者。init 只建立本機身分，不會自動核准。
中介層登入資料空間工作平台，在 local Connector 示範 → 中介層 →「進入中介層管理：Connector 接入與授權」，分別選取各自的 enrollment.json，按「核准接入並註冊公鑰」。角色由註冊檔識別；在對應機器列按「下載 Provider 設定檔」或「下載設定檔」，交付各自持有人並命名 config.json，放在對應程式旁。
管理者在管理頁的「核發 Provider／Consumer 角色登入帳號」建立各自帳號，綁定正確的角色及機器編號，再安全交付帳密。
資料空間工作平台帳號用於人員申請及審核；state/identity.pem 用於 Connector 機器驗證。不要分享或跨機器複製私鑰。
已有 config.json、enrollment.json、state/ 的機器不要再 init。更新時保留這些檔案及 source.json、metadata.json、TMS 認證檔、cacert.pem、received/。

三、驗證機器、準備 Provider 來源與 metadata
Provider 資料夾：
    python3 provider.py identity
Consumer 資料夾：
    python3 connector.py identity
核對各自 machine_id 與角色。如果出現 CERTIFICATE_VERIFY_FAILED，依本文件後半部的 HTTPS 憑證說明設定可信 CA。已有 cacert.pem 時，各新終端機先執行：
    export SSL_CERT_FILE="$PWD/cacert.pem"

Provider 的 source.json 設定自己的 TMS API 完整網址及認證。範例：
    {
      "mode": "tms_http",
      "url": "http://www.1968.com.tw/TMSEventService/TrafficIncident.ashx?type=json",
      "allow_http": true,
      "timeout_seconds": 35,
      "auth": {"type": "cookie", "file": "tms-cookie.txt"}
    }
tms-cookie.txt 必須是 Provider 有權使用的有效 TMS 認證，留在 Provider 端，Consumer 不需要這份 Cookie。既有來源設定不要用範例覆蓋。
依 metadata.example.json 建立自己的 metadata.json，填商品描述、版本、欄位定義與 data_mode=live。
    python3 provider.py test-source --metadata metadata.json
    python3 provider.py submit-metadata --file metadata.json
中介層在管理頁找到該 metadata，檢查內容、填審核理由，按「核准並發布到目錄」。已發布商品不必每次 demo 都重送。

四、啟動雙方 Connector
Provider 終端機：
    python3 provider.py start
Consumer 終端機：
    python3 connector.py start
等兩端顯示 ready，保留這兩個視窗運行。Consumer 另開一個終端機，進入相同 Consumer 資料夾執行後續指令。
    python3 connector.py catalog
確認可看到自己的 Provider 已核准的商品與 metadata 編號。
資料路徑是 TMS API → local Provider → gcloud HTTPS relay → local Consumer；Provider 必須保持上線。

五、用瀏覽器完成三方合約流程
資料空間工作平台：https://workbench.104.199.194.198.sslip.io/
每次登入後先選「local Connector 示範」，再選該角色頁。
頁面上的 Provider／Consumer／中介層按鈕只切換功能頁，不會切換登入身分。
使用同一瀏覽器時按「登出」再登入另一角色；也可使用不同瀏覽器設定檔分別保持登入。

1. Consumer 持有人用綁定自己 local Consumer 的帳號登入。
   選「Consumer｜資料使用者」，在「Consumer｜申請資料合約」選正確商品與 metadata，填申請用途及授權天數，按「提出合約申請」。
   記下申請編號；此時顯示「等待 Provider 確認」，尚未取得合約。
2. Provider 持有人用綁定該商品 Provider 機器的帳號登入。
   選「Provider｜資料提供者」，在「Provider｜合約申請確認」找到同一申請，確認 Consumer、用途、期限及 metadata，填審核意見，選「確認提供資料」，按「提交 Provider 確認」。
   狀態變成「等待中介層核准」。
3. 中介層管理者登入，選「中介層｜身分、合約與稽核」。
   在「中介層｜合約審核與終止」找到該申請，填審核意見，選「核准合約」，按「提交中介層核准」。
   狀態變成「中介層已核准」，取得實際合約編號，並顯示合約「生效中」。
機器編號、metadata 編號、申請編號都不是合約編號。若看不到操作欄位，先檢查登入角色、local 情境及帳號綁定的機器。

六、取得資料與再次取用
在 Consumer 額外開啟的終端機執行，把下方「實際合約編號」替換成第五節核准的數字，不要輸入 #：
    python3 connector.py fetch --contract 實際合約編號
預期 status=PASS、audit=MATCHED、record_count 大於 0；資料與收件紀錄保存在 received/。
再次取用同一有效授權：
    python3 connector.py pull
local 情境的下載在本機執行，資料空間工作平台負責申請與審核。

七、終止後驗證拒絕
中介層管理者在 local Connector 示範 → 中介層 →「中介層｜合約審核與終止」找到要終止的有效合約，填「終止原因」，按「終止合約 #該編號」。確認狀態變成「已終止／失效」。
Consumer 執行：
    python3 connector.py pull
預期 HTTP 403。
    python3 connector.py fetch --contract 舊合約編號
預期 expired or revoked。這代表撤銷生效，並非安裝故障；已下載到本機的既有檔案不會被遠端刪除。

八、重新授權後再次取得資料
重新完整執行第五節：Consumer 提出新申請 → Provider 確認 → 中介層核准，取得新的合約編號。
Consumer 執行：
    python3 connector.py fetch --contract 新合約編號
預期 PASS、MATCHED 且收到資料；之後才用 pull 再次取用新的授權。
不能把舊合約恢復為有效，也不能只在終止後直接執行 pull 期待恢復權限。
正常結束 demo 時，可在兩端 start 視窗按 Ctrl+C；保留原設定及私鑰供下次使用。


========== Consumer 安裝、設定與故障排除詳細說明 ==========

每台電腦各自產生身分，由中介層註冊，完成 Consumer 申請、Provider 確認及中介層核准合約後，即可啟動本機 Consumer Connector 取得資料。不需要原部署者的 Mac、SSH、安全通道、gcloud CLI 或 Docker。

## 誰負責哪些步驟？先確認角色

| 角色 | 負責事項 | 使用的身分 |
| --- | --- | --- |
| Consumer 使用者（例如 local 主機 使用者） | 安裝環境、產生自己的金鑰，把註冊資料交給中介平台管理者；收到設定與合約編號後啟動及取用資料。 | 本機 Connector 的機器身分與私鑰。一般使用者不需要持有資料空間工作平台管理帳號。 |
| 中介平台管理者 | 確認申請者及機器用途，決定是否核准接入；登入資料空間工作平台註冊公鑰、啟用機器、交付設定檔，另行核准或終止資料合約。 | 雲端資料空間工作平台管理帳號。此帳號由平台提供，不隨安裝包發放。 |
| Data Provider（資料提供端） | 依平台核准的合約與存取政策提供資料。 | 雲端預設 Provider 或經管理者核准的 local Provider；本 demo 使用固定 TMS 商品。 |

即使同一個人同時操作 local 主機 與管理資料空間工作平台，也是在執行兩個不同角色的步驟。

流程：使用者產生公私鑰 → 交付公鑰註冊資料 → 中介平台管理者審核並註冊／啟用 → 管理者交付設定檔 → 使用者驗證機器身分 → Consumer 申請 → Provider 確認 → 中介層核准資料合約 → 使用者用合約編號取得資料。

**送出 enrollment.json 不等於已獲核准，也不會自動取得憑證或資料權限。**目前版本沒有使用者自助申請後自動發證或自動寄送設定檔的流程；請透過你與平台管理者約定的方式交付註冊資料，等待管理者處理與回覆。

## 1. 下載並確認環境

[下載 consumer-connector.zip](https://github.com/dongpo/data-spaces-connectors/releases/download/connector-v2026.11.29-three-role-preview/consumer-connector.zip)，解壓縮後，在 `consumer-connector` 資料夾開啟終端機。以下指令都在這個資料夾執行。

需先安裝並確保命令列能執行：

- Python 3.10 或以上。
- Java 17 或以上。
- OpenSSL。
- 對外 HTTPS 443 連線。

確認環境：

```bash
python3 --version
java -version
openssl version
```

若顯示找不到指令，請先完成對應軟體安裝並重新開啟終端機。macOS 已完成端到端實測；Linux 使用相同命令；Windows 尚未驗證。

### 建立 Java 環境（macOS）

Consumer 的 Python 指令會啟動 Java EDC；只有 Python、沒有 Java，仍無法啟動。請先安裝 Java 17 或以上的 JDK。以下使用 Temurin JDK 17 的預編譯安裝包，無須編譯 Java 或安裝 Xcode。

1. 在「關於這台 Mac」查看晶片，或執行 `uname -m` 確認終端機架構。Intel Mac 選 `x64`；Apple Silicon 原生環境選 `aarch64`（`arm64`）。若使用 Rosetta，請先確認實際晶片。
2. 開啟官方下載頁：https://adoptium.net/temurin/releases/?version=17&os=mac&package=jdk
3. 選擇 Java 17、macOS、對應架構、JDK，下載 `.pkg`。
4. 雙擊 `.pkg`，依安裝精靈完成安裝；需要時輸入這台電腦的管理員密碼。
5. 在要執行 Consumer 的終端機設定並驗證：

```bash
export JAVA_HOME="$(/usr/libexec/java_home -v 17)"
export PATH="$JAVA_HOME/bin:$PATH"
java -version
```

應顯示 Java 17 版本資訊後，才繼續啟動 Consumer。若仍顯示 `Unable to locate a Java Runtime`，表示安裝尚未成功或系統找不到 JDK，請先完成安裝。

上述 export 只對目前終端機有效，新開終端機執行 `start` 時需再設定。若希望每次 zsh 啟動時自動設定，可將兩行 export 加入自己的 `~/.zshrc`。

Intel Mac 若執行 `brew install openjdk@17` 出現「A full installation of Xcode.app is required」，請使用上述官方 `.pkg` 安裝方式。Homebrew 安裝失敗後，僅設定 JAVA_HOME 並不能建立 Java 環境。

Linux 請透過發行版套件管理工具安裝 OpenJDK 17 或以上的 JDK，並確認 `java -version` 正常。Windows 尚未驗證。

官方安裝文件：https://adoptium.net/installation/macOS

### Python HTTPS 憑證設定（出現 SSL 錯誤時）

若 `identity` 出現 `CERTIFICATE_VERIFY_FAILED`，Python 可能缺少可信任的根憑證。可在 `connector.py` 所在資料夾執行以下指令，下載 curl 官方提供的 Mozilla 根憑證庫：

```bash
/usr/bin/curl --fail --location https://curl.se/ca/cacert.pem --output cacert.pem
export SSL_CERT_FILE="$PWD/cacert.pem"
python3 connector.py identity
```

第一行下載成功後再執行後續指令；`identity` 還需要先完成下方的機器註冊並放好 config.json。此方式不需要 certifi 套件，保留 HTTPS 憑證驗證。若使用此設定，每個執行 `identity`、`start`、`fetch` 或 `pull` 的新終端機，都要先進入 Consumer 資料夾並執行 `export SSL_CERT_FILE="$PWD/cacert.pem"`。若仍無法驗證，請交由管理者確認網路／公司代理的 CA 設定，不要關閉驗證。

根憑證資料來源：https://curl.se/docs/caextract.html

## 2. Consumer 使用者：在新電腦產生金鑰與註冊資料

```bash
python3 connector.py init --name "我的 local Consumer"
```

產生的檔案：

- `enrollment.json`：註冊用公鑰資料，可以交給平台管理者。
- `state/identity.pem`：這台 Consumer 的私鑰，請保留在本機，不要分享或複製給其他 Consumer。

每台電腦都要自行執行初始化，不要複製另一台機器已初始化的整個資料夾。已初始化的機器請保留原私鑰，不必重複執行 init。

完成 init 時，只有本機金鑰及註冊資料產生，平台還不認識這台機器。請把 enrollment.json 交給中介平台管理者，並告知申請者、機器名稱、用途及欲取得的資料。等待管理者核准；不要預期指令會自動把資料送到平台或立即回傳憑證。

## 3. 中介平台管理者：核准接入、交付設定，再另行授權合約

以下操作由持有平台管理帳號的人執行，一般 Consumer 使用者將申請交給管理者即可。

### 3A. 核准機器接入並交付設定

1. 管理者先確認申請者、機器用途及公鑰來源，決定是否同意接入。
2. 中介層以自己的管理帳號登入資料空間工作平台，在管理頁選取 enrollment.json，按「核准接入並註冊公鑰」，再在該 Consumer 機器列按「下載設定檔」取得 config.json，並建立綁定該機器的 Consumer 角色登入；詳見本文件開頭完整操作流程。

config.json 是連線與已註冊機器識別設定，**不是 X.509 憑證，也不是資料存取授權**。本機私鑰從頭到尾留在使用者的機器上；管理者只接收公鑰。

### 3B. 資料目錄與申請合約（完成 3C 設定及 identity 後操作）

Provider 先提交 metadata，由管理者審核發布。中介層的資料目錄與完整欄位展示位於：
https://workbench.104.199.194.198.sslip.io/catalog
此網頁需資料空間工作平台登入；Consumer 使用者不需管理帳號，以下指令以自己的機器身分查詢相同的已發布目錄。

    python3 connector.py catalog
    python3 connector.py catalog --id 123

將 123 換成目錄中的 metadata id。查看 Provider、名稱、摘要、描述版本、schema 欄位定義、時間／空間範圍、更新頻率、資料來源類型與使用條件。synthetic 表示虛構資料，snapshot 表示快照；不要視為即時路況。

    python3 connector.py request-contract --metadata 123 --purpose "填寫實際取用用途" --days 7
    python3 connector.py requests

提交後 pending 等待該 Provider 確認；confirmed 等待中介層核准。兩階段都完成才產生可用 contract_id。請依文件開頭的完整操作流程操作。
Consumer 再執行 requests：approved 的 contract_id 才是 fetch 使用的合約編號；rejected 請查看 review_note、修正用途後重新申請。核准期限使用申請的 1–30 天。
重複提交同一商品的待審或仍有效的已核准申請會回傳原紀錄；合約終止或到期後重新申請才建立新紀錄。

**機器 machine_id、商品描述 metadata id、申請 id 與合約 contract_id 是不同編號。**fetch --contract 必須使用 contract_id，不加 #。
合約保留核准時 metadata 快照與 SHA-256；後來發布的新描述不會改寫既有合約。Provider 必須在線並已顯示 Published approved TMS contract 才能取用。
雲端內部示範與 local Connector 都不可直接核准；必須完成 Consumer 申請、Provider 確認及中介層核准。

### 3C. Consumer 使用者：放好收到的設定檔

使用者將 `config.json` 放在新電腦的 `connector.py` 同一個資料夾：

```text
consumer-connector/
├── connector.py
├── consumer.jar
├── config.json
├── enrollment.json
└── state/
    └── identity.pem
```

註冊身分與合約授權是兩個不同步驟，兩者都必須完成。目前 demo 由管理者在資料空間工作平台核准合約；下載安裝包本身不會取得帳號或資料權限。沒有管理帳號的使用者，請將 `enrollment.json` 交給平台管理者處理。

## 4. 驗證身分並啟動 Consumer

在新電腦執行：

```bash
python3 connector.py identity
```

Connector 會以本機私鑰簽署身分聲明，平台以已註冊的公鑰驗證，通過後由程式取得並使用 access token。使用者不需另外下載或貼上 token，也不會在提交 enrollment.json 時自動得到一張憑證。

成功時會顯示 machine_id、org_id、participant_id，表示機器身分驗證通過；這不代表已取得任何資料合約。若失敗，請管理者確認接入已核准、機器已啟用，以及 config.json 與本機私鑰屬於同一台機器。

確認 Java 環境及必要的 SSL_CERT_FILE 已設定後啟動：

```bash
python3 connector.py start
```

看到 `Native EDC Consumer ready on this machine` 後，保持這個終端機運行。Consumer 的 Java EDC 在這台電腦執行，只使用對外 HTTPS，不需要公開 IP 或開放連入埠。

### 使用新版「啟動 Consumer.command」（macOS）

首次使用前，請先依前述步驟安裝 Java、產生本機身分、由中介平台管理者完成註冊，並把收到的 config.json 放在 connector.py 同一個資料夾。若使用 cacert.pem 解決 Python HTTPS 憑證問題，也請把它留在該資料夾。

1. 雙擊「啟動 Consumer.command」。
2. 啟動檔會切換到自己所在的資料夾，尋找已安裝的 Java、加入 Homebrew 程式路徑，並在 cacert.pem 存在時自動設定 SSL_CERT_FILE。
3. 看到 `Native EDC Consumer ready on this machine` 代表啟動成功，保持該終端機視窗開啟。
4. 另開終端機，進入同一個 Consumer 資料夾，依下一節執行 fetch 取得資料。若使用 cacert.pem，這個新終端機仍須先設定 `export SSL_CERT_FILE="$PWD/cacert.pem"`；啟動視窗的設定不會自動傳到另一個終端機。
5. 停止時，在啟動視窗按 Ctrl+C。

啟動捷徑不會安裝 Java、不會自動註冊或核准身分、不會核准合約，也不會自動下載資料。

若雙擊無法執行，可在該資料夾的終端機執行同一個捷徑：

```bash
sh "./啟動 Consumer.command"
```

這個方式同樣會套用新版捷徑的 Java 與 CA 設定。若 macOS 顯示安全性封鎖，請將完整訊息交給管理者確認。

缺少環境或設定時，視窗會顯示原因並等待按 Enter。若顯示 `EDC failed to start`，在該資料夾執行 `tail -n 80 state/edc.log` 查看原因；若顯示埠被占用，請先確認自己的舊 Consumer 是否仍在運行，不要同時啟動兩份。

### 已有舊版安裝：更新程式與啟動捷徑，保留既有身分

以下適用已完成註冊、已有 config.json 與 state/ 的使用者。本次升級須替換 connector.py、consumer.jar、啟動 Consumer.command、README.txt 及 manifest.json；不要重新執行 init，也不需要重新註冊或重新核准仍有效的合約。

1. 在原本執行 Consumer 的終端機按 Ctrl+C，等待舊程序停止。
2. 備份原本的 Consumer 資料夾到自己的安全位置；備份包含私鑰，不要公開上傳或交給其他人。
3. 下載新版 ZIP，解壓縮到另一個暫存資料夾，避免直接覆蓋原資料夾。
4. 將新版 connector.py、consumer.jar、「啟動 Consumer.command」、README.txt、manifest.json 複製到原本 Consumer 資料夾，取代同名舊檔。舊版程式無法使用local Provider 路由，不能只替換啟動捷徑。
5. 確認下表中的既有檔案仍留在原位置，再從原資料夾雙擊新版啟動檔，或執行 `sh "./啟動 Consumer.command"`。
6. 重啟後，以仍有效的合約編號執行 fetch，建立新的 EDC 協商。不要直接依賴重啟前的 pull 授權；若合約已終止或到期，重新 request-contract，等待 Provider 確認及中介層核准新申請。

| 檔案或資料夾 | 更新時如何處理 | 用途 |
| --- | --- | --- |
| 啟動 Consumer.command | 用新版取代舊版。 | 啟動捷徑，包含 Java 與 CA 環境設定。 |
| README.txt | 可更新為新版。 | 離線操作說明。 |
| config.json | 保留原檔，不刪除、不換成別台機器的設定。 | 管理者交付的該機器識別與連線設定。 |
| state/（整個資料夾） | 保留，尤其 state/identity.pem。 | 本機私鑰、管理金鑰及執行狀態；遺失私鑰就無法使用原機器身分驗證。 |
| enrollment.json | 保留原檔。 | 與原私鑰對應的公鑰註冊資料。 |
| cacert.pem（若有） | 保留在原資料夾。 | 新版捷徑會自動載入的 HTTPS CA 憑證庫。 |
| received/（若有） | 保留。 | 已下載資料與下載紀錄。 |
| connector.py、consumer.jar | 必須用新版替換。 | 支援依合約連接指定的local Provider。 |
| src/ | 可用新版替換。 | 擴充來源，非機器設定。 |

請從原本已註冊的資料夾啟動，不要直接在新解壓縮的空白安裝目錄啟動。若缺少 config.json，表示可能開錯資料夾；先找回原安裝，不要重新建立身分。

ZIP 附帶的 manifest.json 與 SHA256SUMS.txt 是該次發布套件的校驗資訊，不是機器身分或執行設定。局部替換捷徑後，舊安裝中的 manifest.json 不會自動更新；如需校驗，請以新下載 ZIP 的校驗碼與包內 manifest.json 驗證發布檔案，不要用舊 manifest 判斷新版捷徑。

## 5. 取得資料

另開一個終端機，進入同一個 `consumer-connector` 資料夾。若前面使用了 cacert.pem，先執行 `export SSL_CERT_FILE="$PWD/cacert.pem"`。將下方範例 `123456` 換成管理者核准給這台機器的實際合約編號：

```bash
python3 connector.py fetch --contract 123456
```

這一步會進行 EDC 合約協商、取得資料存取授權並下載資料。資料由合約指定的 Provider 提供：可為雲端 TMS 來源，或 local Provider 設定的 TMS JSON 快照／示範資料。請向提供者確認資料來源與更新時間；快照不代表即時資料。

成功時顯示 `PASS`、`MATCHED`、資料筆數、SHA-256 及實際檔案路徑。下載結果位於本機 `received/`：

```text
received/
├── … .json          # 下載的資料
└── … -receipt.json  # 下載紀錄與校驗資訊
```

同一個有效資料存取授權（EDR）下再次取用：

```bash
python3 connector.py pull
```

## 6. 終止合約、重新授權與停止

- 合約已終止或授權過期時，舊授權不能繼續取得資料。
- 對仍已發布的 metadata 重新執行 request-contract，Provider 確認且中介層核准後，以 requests 取得新 contract_id，再執行 `python3 connector.py fetch --contract 新合約編號`，將「新合約編號」替換成實際數字。
- 停止 Consumer：在執行 `start` 的終端機按 `Ctrl+C`。
- 本機 Consumer 重啟後，請使用 `fetch` 重新協商，不要直接依賴前次 EDR。

## 常見問題

| 情況 | 處理方式 |
| --- | --- |
| `Unable to locate a Java Runtime` | 依上方 Java 安裝步驟安裝 JDK，確認 java -version 成功後再啟動。 |
| `EDC failed to start` | 先檢查 java -version；再執行 tail -n 80 state/edc.log 查看實際原因。 |
| `CERTIFICATE_VERIFY_FAILED` | 依上方 Python HTTPS 憑證設定操作；不必重新註冊身分。 |
| 找不到 `config.json` | 把管理者下載的該機器設定檔放到 `connector.py` 同一個資料夾。 |
| 身分驗證失敗 | 請管理者確認機器已註冊且啟用，並確認設定檔與本機私鑰屬於同一個身分。 |
| 取得資料被拒絕 | 先確認填入的是合約編號而非機器編號，再確認合約屬於這台機器、已核准且未到期或終止；重新核准後使用新合約編號執行 `fetch`。 |
| 無法連線到本機 Consumer | 確認第一個終端機的 `start` 仍在運行，且兩個終端機操作的是同一份安裝。 |
| 本機埠已被占用 | 停止自己的舊 Consumer 實例。同機多實例需各自使用不同 --home 目錄，並在各自 config.json 設定不同 base_port（五個連續埠）與 proxy_port，例如第二組使用 40191 與 40196；每個實例須獨立註冊。 |

本機診斷紀錄位於 `state/edc.log`。不要公開分享私鑰、設定中的憑證或完整交易授權資訊。

## 版本與限制

版本：Consumer Connector 2026.11.29，Native Eclipse EDC 0.14.1。
本文件可離線閱讀；註冊、授權與取得資料仍需連線至雲端平台。
安裝包不包含管理帳號、私鑰或機器設定檔。校驗碼另附於 GitHub Release 的 SHA256SUMS.txt。
本次更新新增 catalog、request-contract、requests，並將 metadata 快照寫入下載 receipt。請依更新步驟替換完整程式檔案。雙端透過有身分驗證的 gcloud HTTPS relay 交換；不是直接 P2P。Provider 離線時無法取得新資料；重啟後以 fetch 重新協商。
此版本適用本平台；內部仍使用 demo mock IAM、EDC 記憶體 stores，尚未宣告正式聯邦 IAM 或所有第三方 EDC 互通認證。
原下載曾被 Chrome 標示為危險檔案，原因尚未確認；GitHub 發布不代表已取得 Google 安全審核。

## Metadata 與使用條件的限制

本版固定 TMS 商品 #101、技術版本 #201；metadata.version 是 Provider 提交的描述版本，與平台技術版本不同。已發布不代表該 Provider 現在在線，也不代表 Consumer 已有取用權。
用途與 license 文字是審核依據，不會自動轉為任意政策引擎規則。系統執行機器身分、查詢合約期限與基本 schema／來源模式檢查。下架商品只阻止新申請與核准，既有取用需另行終止合約；已下載資料不會被遠端刪除。

## 取用 local Provider 的 TMS API 資料

本次 Provider 支援在 source.json 指定 TMS API URL 與本機認證檔。Consumer 不需要知道上游 Cookie/token，也不要把它放進自己的設定。
提供者應先執行 provider.py test-source，將 metadata 的 data_mode 改為 live 並提交新版本供中介層審核。你用 catalog 找到該 Provider 的 API 商品版本，再 request-contract 申請、等待核准，啟動 Consumer 後以新 contract_id 執行 fetch。
實際流程：TMS API → local Provider → gcloud HTTPS relay → local Consumer received/。每次 pull 都重新讀取來源 API；來源本身可能傳回相同內容，不代表故障。API 讀取不保證來源事件的即時性。
先前 snapshot 商品的合約仍綁定原 metadata，不能直接拿來取用改成 live 模式的來源。若 API 認證失敗，由 Provider 更新來源認證；不要重新初始化 Consumer 身分。
