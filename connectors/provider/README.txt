# local Provider Connector：固定 TMS 商品示範版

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


========== Provider 安裝、設定與故障排除詳細說明 ==========

[直接下載 local Provider Connector](https://github.com/dongpo/data-spaces-connectors/releases/download/connector-v2026.11.29-three-role-preview/provider-connector.zip) · [下載 local Consumer Connector](https://github.com/dongpo/data-spaces-connectors/releases/download/connector-v2026.11.29-three-role-preview/consumer-connector.zip)


本安裝包在你的 local 主機執行原生 EDC Control Plane 與 Data Plane。資料來源保留在你的主機，由有合約的 Consumer 透過 gcloud HTTPS relay 取得，不需公開 IP、SSH、Docker 或部署者的 Mac。
這是受控 demo：商品 #101、版本 #201、技術規格與測試合約模板固定；商品 metadata 須提交審核後發布。管理者核准的 Provider 機器代表既有 TMS demo 提供方；尚未提供任意組織／商品自助上架或通用 schema 審核。

## 1. 安裝環境

需要 Python 3.10+、Java JDK 17+、OpenSSL，以及對外 HTTPS 443。macOS 已實測；Linux 可用相同命令但本次未實測，Windows 未驗證。
執行 python3 --version、java -version、openssl version 確認環境。

macOS 建議從 https://adoptium.net/temurin/releases/?version=17&os=mac&package=jdk 下載 Temurin JDK 17 的 .pkg。Intel 選 x64，Apple Silicon 選 aarch64，安裝後重新開啟 Terminal：

    export JAVA_HOME="$(/usr/libexec/java_home -v 17)"
    export PATH="$JAVA_HOME/bin:$PATH"
    java -version

若 Homebrew 要求完整 Xcode，使用上述預編譯 .pkg；只有 export 不會安裝 Java。Linux 請用系統套件管理器安裝 Python 3、OpenJDK 17+、OpenSSL。

下列命令都在解壓縮後的 provider-connector 資料夾執行。
若 Python 出現 CERTIFICATE_VERIFY_FAILED，下載根憑證庫，不要關閉驗證：

    /usr/bin/curl --fail --location https://curl.se/ca/cacert.pem --output cacert.pem
    export SSL_CERT_FILE="$PWD/cacert.pem"

每個新的 Terminal 都須再設定 SSL_CERT_FILE。macOS 啟動捷徑會自動使用同目錄 cacert.pem。

## 2. Provider 使用者產生自己的身分

    python3 provider.py init --name "我的 local Provider"

只把 enrollment.json 交給中介平台管理者。state/identity.pem 是私鑰，留在自己主機，不可交付或複製給其他機器。每台 Provider 與 Consumer 各用自己的身分。
送出檔案不代表已核准，不會自動取得憑證或資料權限。

## 3. 中介平台管理者核准接入

管理者以平台管理帳號登入：
https://workbench.104.199.194.198.sslip.io/admin/consumers

在管理頁選擇 Provider 的 enrollment.json，按「核准接入並註冊公鑰」，再在該 Provider 機器列按「下載 Provider 設定檔」。接著建立綁定此機器編號的 Provider 登入帳號並安全交付持有人。
確認 Provider 區顯示此機器已啟用，下載 Provider 設定檔，透過雙方約定方式交付使用者。
使用者將收到的檔案命名為 config.json，放在 provider.py 同一個資料夾。
config.json 是平台與機器識別設定，不是 X.509 憑證；私鑰始終留在本機。安裝包不含平台管理帳號。

    python3 provider.py identity

成功回應應包含 role: provider 與自己的 machine_id。

## 4. 設定本機資料來源

先用包內明確標示為虛構的 TMS 格式資料測試：

    cp source.example.json source.json
    python3 provider.py check-source

source.json 內容：

    {"mode":"file","path":"tms-demo.json"}

可將 path 改成自己的 TMS JSON 檔案路徑。資料須為非空 JSON 陣列，每筆含 TMSEventID；上限 16 MiB。本 demo 僅做必要欄位檢查，不代表完整 schema 驗證。每次取用重新讀取本機檔案。

### 由 source.json 設定 TMS API 與認證

程式不再內建 TMS URL。請在 local Provider 主機明確設定來源，先從範例複製：

    cp source.http.example.json source.json

source.json 範例：

    {
      "mode": "tms_http",
      "url": "http://www.1968.com.tw/TMSEventService/TrafficIncident.ashx?type=json",
      "allow_http": true,
      "timeout_seconds": 35,
      "auth": {"type": "cookie", "file": "tms-cookie.txt"}
    }

url 是你有權存取的 TMS API 完整網址，可修改主機、路徑與查詢參數；只支援 GET 與 TMS JSON 陣列。不是只填網站首頁。URL 不接受 user:password 或 fragment，不會自動跟隨重新導向；若收到轉址，先確認可信的最終 API 網址再修改設定。
此例 TMS 來源使用 HTTP，因此明確設定 allow_http: true；HTTP 上游不加密 Cookie 與資料。若來源提供 HTTPS，使用其 HTTPS URL 並移除 allow_http。HTTPS 保留憑證驗證，不提供關閉 TLS 驗證的選項。

使用文字編輯器在 Provider 資料夾建立 tms-cookie.txt，只放來源管理者提供的 Cookie 值，例如多個欄位以分號分隔。不要放 Cookie: 前綴，也不要把真實認證貼到共享命令、metadata 或 GitHub。安裝包不包含可用 Cookie；平台登入帳號、Connector 私鑰及 TMS 上游 Cookie 是不同認證。

    chmod 600 tms-cookie.txt

auth 支援下列設定，file 路徑相對於 Provider 安裝／--home 目錄；認證檔只留在本機：

- Cookie：{"type":"cookie","file":"tms-cookie.txt"}
- Bearer token：{"type":"bearer","file":"tms-token.txt"}；檔案只放 token，不加 Bearer 前綴。
- API key header：{"type":"header","header":"X-API-Key","file":"tms-api-key.txt"}；header 改成來源要求的名稱。
- 無認證：{"type":"none"}；只有來源確實允許匿名讀取才使用。

認證檔必須是一行非空值。url、認證方式及 timeout_seconds 可在 source.json 修改；每次取用都會重新讀取設定與認證檔。上游認證過期時，向來源管理者取得新值，更新本機檔案，不需把它交給 Consumer。

### 先做來源連線測試

    python3 provider.py test-source

不需先啟動 EDC 或完成平台接入，這個命令會直接呼叫設定的 TMS API，檢查 HTTP 200、16 MiB 上限、有效非空 JSON 陣列及 TMSEventID，輸出筆數、資料量、SHA-256、耗時、認證類型與是否加密；不輸出 Cookie/token、完整 URL 查詢參數或資料本體。
若已準備 metadata.json，可連同欄位定義驗證：

    python3 provider.py test-source --metadata metadata.json

API 讀取模式須將 metadata.data_mode 設為 live，並如實描述來源更新頻率；live 表示直接讀取 API，不保證來源資料每次更新或具即時性。舊的 snapshot metadata 合約不適用此模式，請提交新的 metadata 版本並重新申請合約。
check-source 仍可使用；test-source 是建議的連線診斷入口。HTTP 401/403 表示需檢查來源認證與權限；非 JSON 回應可能是登入頁或錯誤端點；連線失敗請確認 URL、網路、TLS CA 與 timeout_seconds。
目前已確認此範例 TMS API：有效 Cookie 回應 HTTP 200 與 30 筆資料，不附 Cookie 回應 HTTP 403。結果是測試當時的狀態，不保證未來 API 或 Cookie 永久有效。

## 5. 啟動 Provider

    python3 provider.py start

macOS 也可雙擊「啟動 Provider.command」，或執行：

    sh "./啟動 Provider.command"

捷徑尋找已安裝 Java、載入 cacert.pem 並檢查 config.json、私鑰、source.json；不會代為安裝或核准接入。看到 Native EDC Provider ready 後保持視窗開啟，Ctrl+C 停止。
Java 兩個程序及來源服務只監聽 127.0.0.1。預設使用 45191–45195、45181、45182、45185、45196、45197；埠被占用時先停掉自己的舊 Provider。
錯誤診斷：state/control.log、state/data.log。資料讀取摘要在 state/source-last-read.json。

## 6. 提交 metadata，由中介層審核發布

Provider 完成身分接入後，在 provider.py 所在資料夾：

    cp metadata.example.json metadata.json

編輯 metadata.json：title（名稱）、description（摘要）、version（描述版本）、publisher（提供者）、contact（聯絡方式）、license（使用條件）、keywords、update_frequency、spatial_coverage、temporal_coverage、data_mode 與 schema。
data_mode 必須是 synthetic（虛構）、snapshot（快照）或 live（即時來源）。範例是虛構資料；若改用自己的快照，請同步修改描述、範圍與模式，不可將快照標為即時。
schema.type 固定為 array；fields 每項包含 name、type、description、required。型別支援 string/number/integer/boolean/array/object。TMS 必須包含 required: true 的 string TMSEventID。
Provider 每次讀取資料時會檢查合約保存的必填欄位、型別與來源模式；不符合就不交付資料。這是基本 schema 檢查，尚非完整 JSON Schema 或語意／品質驗證。
metadata 不可包含來源路徑、Cookie、私鑰或密碼；來源憑證只留在本機。未定義的欄位會被拒絕，檔案上限 32 KiB。

    python3 provider.py submit-metadata --file metadata.json
    python3 provider.py submissions

回傳的 id 是 metadata 編號，不是合約編號。初始 status 為 pending，此時不會出現在 Consumer 目錄。提交內容會產生 SHA-256；重送相同內容返回同一筆，不重複建立。

中介平台管理者登入 https://workbench.104.199.194.198.sslip.io/admin/consumers ，在「資料商品 metadata 審核」展開完整 metadata，填寫審核理由，按「核准並發布到目錄」或「退回 metadata」。
Provider 使用 submissions 查看狀態與理由；退回後修改內容、遞增 version，再 submit-metadata 產生新紀錄。已審核版本不可覆寫；同一份被退回的內容原樣重送仍是原紀錄。

發布後可在中介層頁面查看完整目錄與欄位表：
https://workbench.104.199.194.198.sslip.io/catalog

此頁需資料空間工作平台登入；Consumer 不必持有管理帳號，可使用自己的機器身分執行 connector.py catalog 查詢相同的已發布內容。
新描述版本會形成新的 metadata id；舊版不自動下架，需要時由管理者填理由下架。下架阻止新的申請與核准，不會自動終止既有合約；要停止既有取用，另行終止合約。

### Consumer 申請、Provider 確認、中介層核准合約

Consumer 先依新版 Consumer README 完成安裝、身分註冊與 identity。以下在 Consumer 資料夾執行，將 123 換成目錄中的 metadata id：

    python3 connector.py catalog
    python3 connector.py catalog --id 123
    python3 connector.py request-contract --metadata 123 --purpose "測試 TMS 事件查詢" --days 7
    python3 connector.py requests

request-contract 只建立 pending 申請，不會自動取得合約；申請天數可為 1–30。
Provider 先用自己的角色登入，確認 Consumer、metadata、用途與期限；提交確認後，中介層才能在「中介層｜合約審核與終止」填理由核准或拒絕。核准時建立 TTC 合約並保存 metadata 快照及 SHA-256。授權不會跳到其他 Provider 或後來修改的描述版本。
Consumer 以 requests 查到 approved 與 contract_id，才可取用。重送相同商品的待審／有效已核准申請返回原紀錄；退回、合約終止或到期後可重新提出申請。
Provider 必須保持 start 運行；等畫面顯示 Published approved TMS contract 合約編號，再由 Consumer fetch。

## 7. Consumer 取得資料與確認來源

在 Consumer 主機另開 Terminal，進入 consumer-connector 目錄（必要時設定 SSL_CERT_FILE），將 123456 換成實際合約編號：

    python3 connector.py fetch --contract 123456

成功應顯示 PASS、MATCHED、筆數及 SHA-256。資料與 receipt 位於 Consumer 的 received/。
Provider 的 state/source-last-read.json 會顯示相同來源雜湊，可確認是這台 Provider 讀取的資料。換掉本機來源檔內容後，Consumer 執行 python3 connector.py pull 可取得更新內容（授權仍有效時）。
實際路徑：local Provider Data Plane → 身分驗證的 gcloud HTTPS relay → local Consumer。不是直接 P2P，也不是把資料事先上傳到資料空間工作平台。

## 8. 終止與重新授權

中介層在「中介層｜合約審核與終止」填理由並終止該合約。舊 EDR 的 pull 與舊合約的 fetch 都會被拒絕；已下載的檔案不會被刪除。
Consumer 對目錄中的已發布 metadata 重新 request-contract，先由 Provider 確認，再由中介層審核新申請、核准新合約，等待 Provider 發布，再使用新的 contract_id 執行 fetch。舊授權不會因新合約獲准而復活。
Provider 停用或離線時無法取得新資料。Provider／Consumer 重新啟動後應以 fetch 重新協商，不依賴先前 EDR。

## 9. 更新與保留檔案

先 Ctrl+C 停止，再將新版 provider.py、source_http.py、connector_common.py、provider-control.jar、provider-data.jar、啟動 Provider.command、README.txt、manifest.json 複製到原安裝目錄。
必須保留原 config.json、enrollment.json、整個 state/（尤其 identity.pem）、source.json、metadata.json、資料檔、上游 Cookie 檔與 cacert.pem。不要重新 init，也不要用範例來源覆蓋自己的資料設定。含私鑰的備份只放安全位置。
舊版 Consumer 必須同時更新 connector.py 與 consumer.jar 才支援local Provider，完整更新步驟在 Consumer README。

### 舊版來源設定的更新

原本 mode: file 的 source.json 可繼續使用。原本 mode: tms_http 且只有 cookie_file 的設定須遷移成上述 url + auth 結構；新版缺少 url 會直接報錯，不會默默改用預設來源。保留原 Cookie 檔，將檔名填入 auth.file 即可，不需重新產生機器身分。
升級時必須新增 source_http.py；source.http.example.json 是參考模板，不要直接覆蓋已設定好的 source.json。保留原 source.json、metadata.json、所有認證檔、config.json、enrollment.json、state/、cacert.pem 及資料檔。
Provider 來源讀取錯誤摘要在 state/source-last-error.json；成功讀取摘要在 state/source-last-read.json。測試成功不會自動提交 metadata 或核准合約。

## 版本與限制

版本：connector-v2026.11.29-three-role-preview。
metadata 描述版本與平台技術版本不同：本版固定 TMS 商品 #101、技術版本 #201，各 Provider 可提交自己的 TMS 描述與欄位資訊。不是任意格式／任意組織的通用上架平台。
license 與 purpose 由管理者審核，程式不自動解讀或執行任意法律／用途文字。技術上執行機器身分、合約有效期、查詢權限、基本欄位型別與來源模式限制。已下載資料無法因終止合約而遠端刪除。
Native Eclipse EDC 0.14.1，demo mock IAM、記憶體 stores，未宣告正式聯邦 IAM 或第三方互通認證。審核者記錄為共用資料空間工作平台管理身分 workbench-admin，尚無個別管理者帳號追蹤。
實測範圍與結果見同一個 GitHub Release 說明；本文件離線可讀，接入、審核與交換需要連線。已發布目錄不代表 Provider 此刻在線，取得資料前須由提供者啟動程式。
