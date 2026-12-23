# DevMemory

Bộ nhớ dự án dùng riêng hoặc dùng chung trong nhóm cho Codex, VS Code và Obsidian. Ghi lại **bug, luồng nghiệp vụ, kiến trúc và quy tắc** dưới dạng Markdown. Tìm theo ký hiệu trong code hoặc ý nghĩa tiếng Việt bằng SQLite FTS5, sqlite-vec và multilingual E5 Small INT8. Một container phục vụ nhiều cửa sổ, không cần Ollama, GPU hay API embedding.

## Giao diện web

Giao diện mặc định là **English (EN)**. Chọn **VI** ở góc phải trang đăng nhập hoặc trên thanh đầu trang để dùng tiếng Việt. Trình duyệt lưu lựa chọn bằng cookie trong một năm. Đổi ngôn ngữ không thay đổi tên dự án, nội dung ghi chú hay cấu hình MCP.

Dùng phím mũi tên để di chuyển trong danh sách, Enter để chọn và Esc để đóng. Trình duyệt hỗ trợ CSS `base-select` hiển thị menu theo giao diện sáng hoặc tối. Các trình duyệt khác dùng danh sách chọn của hệ thống.

Đăng nhập, dùng thanh bên để chuyển giữa **Kho kiến thức**, **Dự án**, **Thành viên**, **Kết nối MCP** và **Nhận diện dự án**. Menu chỉ hiện các mục được cấp quyền. Nút mặt trăng hoặc mặt trời ở góc phải đổi chế độ sáng, tối trên trình duyệt này.

- **Thành viên** cho phép tìm theo tên và lọc theo dự án, vai trò. Dùng **Thêm thành viên** cho tài khoản mới hoặc **Phân quyền** cho tài khoản web đã có. Nút ba chấm trên từng dòng mở các thao tác quản lý. Tài khoản ENV chỉ có thể sửa trên máy chủ.
- **Kết nối MCP** chứa token cá nhân và mẫu cấu hình Codex. **Nhận diện dự án** có hướng dẫn cấp User dùng đường dẫn local đã đăng ký, không yêu cầu sửa repo.
- Trong **Kho kiến thức**, nhấn thẻ thống kê để lọc theo loại ghi chú. Nhấn lần nữa để bỏ lọc.
- Chọn loại bằng thẻ hoặc danh sách để hiện bộ lọc **Trạng thái**. Lỗi (Bug) có **Đang mở / Đã sửa**. Luồng, Kiến trúc và Quy tắc có **Bản nháp / Đã xác minh**. Chọn trạng thái để lọc ngay hoặc chọn **Mọi trạng thái** để xem lại cả nhóm. Đổi loại sẽ đặt lại trạng thái. Có thể kết hợp với từ khóa và tìm kiếm ngữ nghĩa.

- Danh sách web hiển thị 40 ghi chú mỗi trang. Dùng mũi tên cạnh số trang trên thanh lọc hoặc ở cuối danh sách. Đổi từ khóa hoặc bộ lọc sẽ quay về trang đầu.
- Trên web, kết quả phải chứa đủ các từ khóa, không phân biệt hoa thường và dấu tiếng Việt. Từ cuối có ít nhất ba chữ cái có thể khớp phần đầu của từ dài hơn. Mã ngắn và số như QR, 123 cần khớp trọn từ. **Xếp hạng bằng E5** ưu tiên kết quả gần nghĩa trong nhóm đã khớp khi chỉ mục sẵn sàng. Tìm kiếm qua MCP vẫn có thể tìm theo ý nghĩa mà không cần trùng mọi từ.

### Duyệt theo chức năng

Ở **Kho kiến thức**, mở mũi tên bên cạnh mã chức năng để chọn nhánh con hoặc loại ghi chú. Chọn tên để xem mô tả, đường dẫn client/API và các luồng liên quan. Đường dẫn lấy từ danh mục và trường `files` của những ghi chú đã được gắn nhãn. Thẻ thống kê đếm theo chức năng và mô-đun trước khi lọc loại, trạng thái hoặc từ khóa. Một ghi chú có nhiều nhãn trong cùng nhánh chỉ được tính một lần. **Tìm xuyên chức năng** bỏ giới hạn nhánh và giữ các điều kiện khác. **Xóa bộ lọc** trở về toàn bộ dự án.

Trong **Ghi chú mới** hoặc **Sửa**, chọn một hay nhiều nhãn đã xác nhận. Chọn nhãn trong trang chi tiết để chuyển đến chức năng tương ứng. Không chắc chắn thì để trống. **Chưa phân loại → Báo cáo phân loại toàn dự án (.md)** liệt kê key, mô-đun, loại và trạng thái của ghi chú thiếu nhãn hoặc mang mã ngoài danh mục, kèm danh sách tệp lỗi nếu có. Báo cáo dùng tất cả các trang, bỏ qua bộ lọc và không chứa nội dung ghi chú. Tài khoản cần có quyền đọc dự án.

#### Thêm chức năng con theo màn hình

Trong thanh bên, chọn nhóm rồi nhấn **Thêm chức năng con** (EN **Add menu item**). Nhập tên menu và đường dẫn đã kiểm chứng trên màn hình hoặc trong mã nguồn. Chỉ nhập phần đường dẫn, bỏ tên miền, query và dữ liệu cá nhân. Xác nhận, bấm **Chèn vào danh mục**, kiểm tra nội dung rồi **Lưu ghi chú**. Nếu chưa có danh mục, DevMemory chuẩn bị một ghi chú kiến trúc mới. Nếu danh mục đã xác minh, cần quyền quản trị dự án để chỉnh sửa.

Có thể dán trực tiếp từng dòng sau vào ghi chú danh mục, thay bằng thông tin thực tế.

```text
Nhóm WAREHOUSE, Chức năng: "Nhập hàng", Route: /stock/receive
```

Cũng có thể dùng bảng Markdown với các cột `Nhóm | Tên menu | Route` hoặc `Tên menu | Route` dưới tiêu đề `## WAREHOUSE`. Trường `Route` thể hiện đường dẫn đã xác nhận. Cột `URL` chỉ cung cấp thông tin hiển thị và vẫn cần bằng chứng riêng. Nếu thiếu mã con, DevMemory tạo mã theo nhóm và đường dẫn, ví dụ `WAREHOUSE.STOCK.RECEIVE`. Có thể dùng cột `Mã` để chỉ định mã ổn định nếu route thay đổi. Hai chức năng cùng mã cần được rà soát trước khi sử dụng. Tìm theo tên, mã hoặc đường dẫn trong ô tìm chức năng ở thanh bên hay trong hộp chọn nhãn. Việc thêm menu không tự gắn nhãn vào ghi chú cũ.

#### Danh mục shared-feature-taxonomy

Mỗi dự án dùng một ghi chú có key `shared-feature-taxonomy`, mô-đun `shared`. Nếu đã có ghi chú, giữ nguyên nội dung và bổ sung một bảng Markdown hoặc khối YAML/JSON có cấu trúc khi cần. Ví dụ minh họa dưới đây dùng dữ liệu giả. Chỉ khai báo mã con thật sau khi đối chiếu mã nguồn.

```yaml
features:
  - code: WAREHOUSE
    description: Theo dõi nhập và xuất hàng.
    client: [client/views/stock]
    api: [api/routes/stock.php]
  - code: STOCK-IN
    parent: WAREHOUSE
    name: Nhập hàng
    description: Ghi nhận hàng về kho.
    evidence: ["POST /stock/receive", "InventoryController::receive"]
    client: [client/views/stock/receive.js]
    api: [api/Services/StockService.php]
```

Bảng tương đương dùng các cột `Code | Parent | Name | Description | Client | API | Evidence`. Có thể dùng nhiều đường dẫn ngăn cách bằng dấu phẩy. Mã cấp cao gồm AUTH-COMMON, MARKETING, SPECIALIZE, PURCHASING, PLANNING, MANUFACTURE-MPC, WAREHOUSE, PRODUCT-STORAGE, ACCOUNTING, DMS, SUMMARY-QA, HR và INTEGRATION. Khi thiếu danh mục hoặc không đọc được cấu trúc, giao diện cảnh báo và chỉ cung cấp các mã cấp cao. Mã con cần có cha hợp lệ, mã duy nhất và tham chiếu cụ thể đến route, controller, service, model hoặc JavaScript. DevMemory kiểm tra định dạng tham chiếu. Người duyệt chịu trách nhiệm xác nhận bằng chứng trong repo. Máy chủ không quét mã nguồn.

Trường YAML `feature_codes: [WAREHOUSE, ACCOUNTING]` nằm ở đầu mỗi file Markdown. Trường này là tùy chọn. Không tự gán nhãn từ tên file, key hoặc nội dung. Ghi chú cũ được đọc ngay, không cần chuyển đổi hàng loạt. Khi chỉ sửa nhãn, ứng dụng giữ nguyên nội dung, thời điểm cập nhật, trạng thái và các trường khác. Quyền sửa ghi chú `verified` vẫn dành cho quản trị viên.

- `GET /features/{project}` trả danh mục và số lượng. `GET /features/{project}/review.md` tải báo cáo.
- `POST /search`, `POST /export` và MCP `memory_search` nhận `feature` (mã, `unclassified` hoặc bỏ trống) cùng `module`. Tìm theo mã cha bao gồm nhánh con.
- `POST /notes` và MCP `memory_save` nhận `note.feature_codes`. Khi cập nhật, gửi `expected_hash` mới nhất. Bỏ trường nhãn để giữ nhãn cũ, dùng `[]` để xóa toàn bộ nhãn.

### Xuất ghi chú ra Markdown

Trong **Kho kiến thức**, chọn dự án, chức năng, mô-đun, loại, trạng thái và nhập từ khóa nếu cần. Nhấn **Xuất MD** (EN **Export MD**) để tải một tệp UTF-8 chứa toàn bộ kết quả trên mọi trang. Số trên nút là tổng số ghi chú khớp khi tìm kiếm. Bỏ các bộ lọc để xuất toàn bộ dự án. Nút tạm khóa khi đang tìm hoặc khi không có kết quả.

Mọi tài khoản có quyền đọc dự án đều có thể xuất. Tệp gồm nội dung đầy đủ, mã ghi chú, trạng thái, mô-đun, thời gian cập nhật và các bằng chứng, đường dẫn, commit nếu có. Chỉ nhãn được dịch theo ngôn ngữ giao diện. Dữ liệu được đọc lại lúc nhấn nút. Hãy giữ tệp tải xuống ở nơi riêng tư.

## Dùng chung cho nhóm

1. Root đăng nhập, mở **Dự án**, dùng dự án hiện có hoặc tạo mã mới một lần. Các repo backend và frontend có thể dùng cùng mã.
2. Vào **Thành viên → Thêm thành viên**. Tạo riêng mỗi người một tài khoản, chọn dự án và quyền. Gửi mật khẩu riêng qua kênh an toàn. Người nhận đổi mật khẩu trước khi tạo token. Để thêm dự án cho cùng một người, dùng **Phân quyền tài khoản web**.
3. Trong **Nhận diện dự án**, chọn dự án, nhập `api,client`, tải ZIP và giải nén vào thư mục cha. Mỗi thư mục chứa một file ẩn `.devmemory.json`. Nếu repo dùng tên khác, đặt file tương ứng vào gốc repo. Commit file này cùng hướng dẫn từ [AGENTS.md](integrations/AGENTS.md), giữ nguyên chỉ dẫn khác. Mỗi repo chỉ cần làm một lần.
4. Mỗi người đăng nhập **Kết nối MCP → Tạo token**. Chọn dự án, tên thiết bị, quyền, thời hạn và lưu token ngay. Cấu hình IDE theo mẫu trên trang hoặc hướng dẫn bên dưới. Không chia sẻ token root. Mở phiên mới, yêu cầu agent đọc file và gọi `memory_get_project` cho từng repo trước khi ghi.

Ví dụ tham số của `memory_get_project` với một repo có file nhận diện.

```json
{"marker":{"version":1,"project":"erp","module":"api"}}
```

Agent đọc file ở máy developer. Máy chủ chỉ nhận thông tin được truyền qua MCP. Root cũng có thể liên kết Git remote tại **Nhận diện dự án**, dùng dạng `github.com/org/repo`. Git qua SSH và HTTPS có thể khớp cùng repo. Nếu marker, remote đã đăng ký và đường dẫn đã biết mâu thuẫn, hệ thống từ chối nhận diện. Các thông tin này không cấp quyền. Server kiểm tra quyền theo tài khoản và dự án.

Dùng `note.module` cho ghi chú mới. Ghi chú cũ mặc định là `shared`. Mỗi dự án dùng chung không gian khóa theo loại ghi chú, nên thêm tiền tố module cho key mới và đường dẫn file. Ví dụ `api-create-order`, `api/app/Order.php`. Module là nhãn phân loại, mọi thành viên có quyền đọc dự án đều xem được tất cả module.

| Vai trò | Phạm vi |
|---|---|
| Root | Tạo dự án, liên kết Git, quản lý tài khoản và mọi quyền |
| Project Admin | Đọc, ghi, duyệt verified và phân quyền Developer hoặc Viewer cho tài khoản web đã có trong phạm vi dự án |
| Developer | Đọc, ghi draft và xử lý bug |
| Viewer | Chỉ đọc |

Token cá nhân cấp cho đúng một dự án, tối đa 365 ngày. Token chỉ đọc không thể ghi dù chủ tài khoản là root. Chỉ token root trong ENV có quyền chạy `memory_reindex`. Khi gỡ thành viên hoặc khóa tài khoản, các token cá nhân liên quan bị thu hồi. Đổi hoặc đặt lại mật khẩu web sẽ thu hồi hết token cá nhân của tài khoản đó. Tài khoản và token khai báo trong ENV được quản lý qua cấu hình máy chủ.

### Giữ dữ liệu khi đổi tên dự án

Có thể đặt biến môi trường trên Railway như `DM_PROJECT_LABELS={"erp":{"name":"Tên mới","id":"new-id"}}`. ID cũ và ID mới cùng trỏ vào Vault cũ, `memory_get_project` trả về ID mới. Không tạo thêm dự án trùng ID. Dùng `id` và `name` trực tiếp trong mục YAML nếu chạy Docker Compose.

Khi nâng cấp Railway từ bản cũ, ứng dụng tạo một bản sao `config/` và `vault/` trong `/storage/backups/before-team-v1.tar.gz` nếu có dữ liệu. Bản sao này nằm cùng volume. Sao lưu định kỳ riêng cả dữ liệu và cấu hình trước khi thay đổi hạ tầng. Khi cần quay lại bản cũ, giữ nguyên volume và các biến ENV. Bản cũ không hỗ trợ tài khoản web, token cá nhân hoặc ghi chú có trường module. Khôi phục bản sao vào thư mục trống để đối chiếu trước, tránh ghi đè thay đổi mới.

## Deploy trên Railway

Dùng cho một máy chủ chạy liên tục. Web có trang đăng nhập, MCP yêu cầu Bearer token. Với tên miền Railway, bất kỳ ai biết URL đều có thể mở trang đăng nhập và kiểm tra `/health`. Muốn ẩn cả trang đăng nhập khỏi Internet, dùng mạng riêng hoặc VPN. Hãy kiểm tra giá gói, RAM, ổ đĩa và giới hạn thanh toán của tài khoản trước khi triển khai.

1. Tạo service từ repo GitHub này, chọn nhánh `main`. Railway đọc [railway.toml](railway.toml) và Dockerfile. Chuẩn bị các thiết lập dưới đây trước khi deploy. Nếu lần đầu khởi động sớm hơn, ứng dụng sẽ từ chối chạy cho đến khi có cấu hình.
2. Gắn **một Volume** tại `/storage` cho service, giữ **một replica**. Volume chứa Vault, SQLite, cấu hình dự án và model. Xóa volume có thể làm mất dữ liệu. Thiết lập sao lưu riêng trước khi dùng dữ liệu thật.
3. Trong Variables, đặt `ROOT_USER`, `ROOT_PASSWORD` và token riêng cho từng client cần dùng MCP như phần phân quyền bên dưới. Tạo giá trị ngẫu nhiên bằng `openssl rand -hex 32`, chạy riêng cho từng bí mật. Không dán giá trị vào chat hay commit lên GitHub. Cloud không chạy setup.sh nên không sinh mật khẩu tự động.
4. Chọn **Generate Domain**. Ứng dụng dùng PORT và RAILWAY_PUBLIC_DOMAIN của Railway. Nếu dùng tên miền riêng, đặt PUBLIC_ORIGIN thành địa chỉ HTTPS chính xác. Chỉ sử dụng một tên miền chính.
5. Deploy, chờ `/health` trả về `{"status":"ok"}`. Mở `/login` để đăng nhập. Cập nhật URL server của Codex hoặc VS Code thành `https://<tên-miền>/mcp` và nhập token của đúng tài khoản. Gọi memory_get_project từ cả hai workspace để xác minh cấu hình.

Bản cloud mới khởi tạo dự án `erp` trống. Dữ liệu Obsidian trên máy cá nhân không tự đồng bộ. Để hỗ trợ đường dẫn workspace cũ, đặt biến **DM_PROJECTS_JSON** theo mẫu dưới, dùng đường dẫn thực tế trên máy chạy VS Code. Chỉ các chuỗi đường dẫn được dùng để xác định dự án. Server không đọc nguồn trên máy bạn.

```json
{"erp":{"name":"ERP","roots":["/home/user/Projects/ERP/api","/home/user/Projects/ERP/client"]}}
```

Khi được đặt, biến này cập nhật danh sách dự án trong `/storage/config/projects.yaml` mỗi lần khởi động. Nếu bỏ biến, cấu hình đã lưu được giữ lại. Model tải một lần vào volume và được kiểm tra SHA-256. Với máy ít RAM, đặt `DM_DOWNLOAD_MODEL=0` từ lần khởi tạo đầu để chỉ dùng FTS5. Tùy chọn này không xóa model đã tải.

## Cài trên Ubuntu x86-64

Cần Git, Python 3.10 trở lên, Docker Engine và Docker Compose v2 hỗ trợ `--wait`. Chạy với tài khoản thường đã có quyền dùng Docker. Thay các đường dẫn bên dưới bằng thư mục dự án có thật, có thể chỉ truyền một thư mục.

```bash
git clone https://github.com/NQAnh01/DevMemory.git
cd DevMemory
bash setup.sh erp "$HOME/Projects/ERP/api" "$HOME/Projects/ERP/client"
curl -fsS http://127.0.0.1:8765/health
```

Nếu chưa chọn dự án, chạy `bash setup.sh` rồi sửa `config/projects.yaml`. Script chỉ khởi tạo cấu hình lần đầu. Mỗi lần chạy sẽ kiểm tra model, build image và chờ dịch vụ sẵn sàng. Có thể dùng `SKIP_MODEL=1 bash setup.sh` để bỏ qua bước tải E5. Khi chưa có model, tìm kiếm từ khóa vẫn hoạt động. Để bổ sung E5, chạy `python3 app/download.py`.

- Đăng nhập [Dashboard](http://127.0.0.1:8765/) để tìm và đọc ghi chú theo dự án. Trang web không ghi lịch sử tìm kiếm. Chọn một hàng để xem toàn văn.
- Trong Obsidian, dùng **Open folder as vault** và chọn thư mục `vault/` của bản clone. Có thể đóng Obsidian khi lập trình.
- Dữ liệu ban đầu trống. DevMemory chỉ nhận kiến thức từ công cụ MCP và các ghi chú đúng định dạng trong Vault. Không có tiến trình quét code hoặc thu thập cuộc hội thoại.

## Đăng nhập và nâng cấp từ bản cũ

Bản này bắt buộc đăng nhập dashboard và xác thực Bearer riêng cho MCP. Với bản đã cài, giữ nguyên Vault và cấu hình. Chạy trong thư mục DevMemory bằng tài khoản sở hữu dữ liệu.

```bash
git pull --ff-only
bash setup.sh
code .env
```

Nếu chưa có thông tin root, setup tạo `ROOT_USER=root` cùng mật khẩu ngẫu nhiên và tạo `MCP_TOKEN` nếu thiếu. Xem chúng ngay trên máy trong `.env`. Mật khẩu và token là hai bí mật khác nhau. Không chia sẻ file này. Nếu tự cấu hình theo [.env.example](.env.example), phải điền mật khẩu root trước khi chạy. Cấu hình root thiếu một trường hoặc tài khoản không hợp lệ sẽ khiến ứng dụng không khởi động. Tránh chạy lại bản cũ chưa bảo vệ trên cổng công khai.

Đăng nhập ở http://127.0.0.1:8765/login. Phiên tối đa 8 giờ, hết hiệu lực khi đăng xuất hoặc khởi động lại. Đăng nhập sai nhiều lần sẽ bị giới hạn tạm thời. Dùng nút **Ghi chú mới** để tạo ghi chú. Mở một ghi chú và chọn **Chỉnh sửa** để cập nhật. Nếu ai đó đã sửa trước, tải lại để đối chiếu.

| Tài khoản | Quyền trên web và MCP |
|---|---|
| ROOT_USER | Đọc, ghi mọi dự án. Có thể gọi memory_reindex qua MCP |
| USER1, USER2, … | Đọc, tạo và cập nhật trong các project ID liệt kê ở PROJECTS1, PROJECTS2, … |
| User thiếu PROJECTS tương ứng | Đăng nhập được nhưng không truy cập dữ liệu |

Thêm từng nhóm sau vào `.env`. Thay nội dung trong dấu nháy bằng mật khẩu riêng, tối thiểu 12 ký tự. Dùng mã dự án đã đăng ký. Cấp quyền qua giao diện cho các tài khoản Web. Tên biến có thể viết thường như `user1`, `password1`, `projects1`. Có thể bỏ qua số hoặc xóa một nhóm mà không cần đánh số lại.

```dotenv
USER1=lan
PASSWORD1='THAY_MAT_KHAU_RIENG_CHO_LAN'
PROJECTS1=erp,shared

USER2=minh
PASSWORD2='THAY_MAT_KHAU_RIENG_CHO_MINH'
PROJECTS2=erp
```

User chỉ truy cập web thì bỏ trống hoặc bỏ hẳn `MCP_TOKEN1`, `MCP_TOKEN2`. Muốn dùng MCP, tạo token riêng cho từng user bằng `openssl rand -hex 32` rồi dán vào biến cùng số. Để trống `MCP_TOKEN=` nếu muốn tắt token root. Không dùng chung token, không truyền token root cho user. Token dùng 32–256 ký tự A–Z, a–z, 0–9, gạch ngang hoặc gạch dưới. File .env phải do quản trị viên sửa, lưu dạng văn bản thuần, quyền 600. Dùng dấu nháy đơn với ký tự đặc biệt, tránh nội suy trong Compose.

Sau mỗi lần đổi mật khẩu, token, quyền hoặc tên miền, tạo lại container để nạp file mới và thu hồi các phiên cũ.

```bash
chmod 600 .env
docker compose up -d --force-recreate --wait
```

## Deploy nội bộ hoặc qua HTTPS

Nếu chỉ dùng cá nhân, giữ nguyên bind loopback của Compose. Có thể dùng VPN hoặc SSH tunnel tới máy chủ, ví dụ `ssh -N -L 8765:127.0.0.1:8765 user@server` rồi mở localhost trên máy của bạn. Để hạn chế cả người có thể thấy trang đăng nhập, dùng firewall hoặc mạng riêng.

Khi dùng tên miền, chạy Caddy trên cùng máy chủ, thay `memory.example.com` trong [mẫu Caddy](integrations/Caddyfile.example) bằng tên miền thật. Cấu hình DNS và HTTPS trước, giữ nguyên Host và X-Forwarded-Proto từ proxy đáng tin cậy. Đặt `PUBLIC_ORIGIN=https://memory.example.com` trong .env, không thêm đường dẫn. Tạo lại container như trên. Truy cập dashboard và MCP qua chính tên miền đó. Cookie HTTPS có Secure, HttpOnly, SameSite=Strict. Không chuyển tiếp cổng 8765 trực tiếp ra Internet. Khi bật chế độ HTTPS, chỉ kiểm tra sức khỏe nội bộ còn dùng được qua HTTP localhost.

Chỉ chạy một tiến trình Uvicorn. Phiên đăng nhập và bộ đếm giới hạn đăng nhập nằm trong RAM. Proxy có thể khiến nhiều người cùng dùng một giới hạn. Phân quyền chỉ áp dụng cho ứng dụng. Không chia sẻ trực tiếp thư mục Vault, database, thư mục clone hay Docker socket với user bị giới hạn. Quản trị viên máy chủ có thể đọc bí mật trong file. Chỉ chia sẻ dự án với người tin cậy vì họ có thể chỉnh nội dung Markdown được Obsidian và agent đọc.

## Kết nối trình soạn thảo

URL local là `http://127.0.0.1:8765/mcp`. Khi đã đặt PUBLIC_ORIGIN, thay bằng URL HTTPS có đuôi `/mcp`. Lấy token tại **Kết nối MCP → Tạo token**. Mỗi client cần header `Authorization: Bearer <token>`. Cookie đăng nhập web không cấp quyền gọi MCP. Nếu nhận 401, kiểm tra token và môi trường tiến trình editor.

**VS Code Chat** — Chạy `MCP: Open User Configuration`, gộp cả `inputs` và `servers.devmemory` từ [mcp.json](integrations/mcp.json). Dùng `MCP: List Servers` để khởi động lại, cung cấp giá trị token khi được hỏi. Dùng cấu hình User thay vì lưu bí mật trong repo.

**Codex** — Cập nhật mục hiện có trong `~/.codex/config.toml` theo [codex.toml](integrations/codex.toml). Không thêm mục trùng. Đặt `bearer_token_env_var = "DEVMEMORY_TOKEN"`. Đóng hoàn toàn các cửa sổ VS Code, rồi chạy trong Bash tại dự án. Dán giá trị token được cấp, không thêm chữ Bearer.

```bash
read -rsp 'DevMemory token: ' DEVMEMORY_TOKEN
echo
export DEVMEMORY_TOKEN
code .
```

Biến chỉ tồn tại trong shell này và các chương trình con. Với cấu hình lâu dài, dùng trình quản lý bí mật của máy để đặt biến lúc mở IDE. Nếu VS Code đang chạy, hãy thoát hẳn trước khi khởi động lại để tiến trình nhận biến mới. Ưu tiên token giới hạn theo dự án cho agent.

Khởi động lại phiên agent. Có thể dùng hướng dẫn cấp User ở phần dưới hoặc gộp [AGENTS.md](integrations/AGENTS.md) vào chỉ dẫn dự án nếu nhóm đã thống nhất. Giữ lại quy tắc sẵn có. Với client không đọc AGENTS.md, thêm các quy tắc đó vào mục chỉ dẫn của client. Agent quyết định gọi công cụ theo chỉ dẫn và quyền đã cấp. Hãy kiểm tra ghi chú đầu tiên trước khi dựa vào tính tự động.

Thử yêu cầu trong dự án đã đăng ký

> Dùng memory_get_project để xác định dự án hiện tại, đọc luồng đăng nhập từ giao diện đến backend. Tra cứu ghi chú cũ trước, sau đó dùng memory_save để cập nhật flow login với tên file và bằng chứng đã đối chiếu. Không lưu câu hỏi của tôi.

## Hook cấp User cho Claude Code và Codex trong VS Code

Cài trên Ubuntu cùng máy với DevMemory local. Chạy trong thư mục **DevMemory cá nhân** bằng tài khoản thường. Cần `/usr/bin/python3` từ 3.10. Thay ID và đường dẫn ví dụ bằng thư mục thật tương ứng với tiền tố file trong ghi chú.

```bash
git pull --ff-only
docker compose up -d --build --wait
python3 -I -B integrations/devmemory_hooks.py install \
  --project erp \
  --root "api=$HOME/Projects/ERP/api" \
  --root "client=$HOME/Projects/ERP/client" \
  --scan-links --codex-usage
python3 -I -B integrations/devmemory_hooks.py doctor
```

1. Dùng **Kết nối MCP** trong DevMemory để tạo token cá nhân giới hạn theo dự án. Trình cài lấy `DEVMEMORY_TOKEN` nếu có, sau đó ưu tiên token đã cài hoặc hỏi kín lần đầu. Dán riêng giá trị token, bỏ tiền tố Bearer. Token nằm trong `~/.config/devmemory/config.json` quyền 600. Không chia sẻ thư mục này. Muốn đổi token, đặt biến môi trường mới và chạy lại install. Thu hồi token cũ trên Dashboard.
2. Trình cài kiểm tra quyền qua `http://127.0.0.1:8765/hooks`, sao chép helper vào `~/.config/devmemory/`, gộp hook vào `~/.claude/settings.json` và `~/.codex/hooks.json`. Có hỗ trợ `CLAUDE_CONFIG_DIR` và `CODEX_HOME`. Dùng cùng môi trường khi gỡ. Giữ cấu hình khác và sao lưu bản trước mỗi lần thay đổi trong thư mục riêng. Cần JSON hợp lệ. Không sửa cấu hình MCP, chỉ dẫn cá nhân hoặc Git của dự án. Mỗi lần cập nhật DevMemory, chạy lại install để cập nhật helper. Cài ID khác để thêm dự án dùng chung máy chủ và token. Cài lại cùng ID sẽ thay danh sách thư mục của ID đó.
3. Khởi động lại VS Code. Mở [Codex](https://developers.openai.com/codex/hooks/) và dùng `/hooks` để xem lệnh, duyệt các mục `devmemory/hooks.py run codex` ở cấp User. Nếu extension chưa hiện lệnh, dùng Codex CLI cùng `CODEX_HOME`. Kiểm tra `/hooks` trong [Claude Code](https://code.claude.com/docs/en/hooks) và xác nhận nếu được hỏi. Bắt đầu phiên mới trong thư mục đã đăng ký. `doctor` kiểm tra kết nối, đăng ký và so sánh bản hook đã cài với script đang chạy. Quyền chạy do từng agent quản lý. Chat của nhà cung cấp khác trong VS Code có thể không phát các sự kiện này.
4. Thử hỏi bằng tên một nghiệp vụ đã lưu. Tải lại **Kho kiến thức → Hoạt động của hook theo mô hình**. Nếu chưa có kết quả, kiểm tra thư mục làm việc của phiên, mã dự án và từ khóa trong tiêu đề ghi chú. Khi hook đã cung cấp đủ bằng chứng, bỏ bước gọi MCP lặp lại. MCP vẫn hữu ích khi cần mở ghi chú đầy đủ, lưu kết quả hoặc xác minh hash.

| Sự kiện | Xử lý tự động | Trần token văn bản |
| --- | --- | ---: |
| SessionStart | Gợi lại tối đa 8 đường dẫn từ phiên khác gần nhất của cùng tài khoản và dự án | 180 |
| UserPromptSubmit | Ưu tiên câu nghiệp vụ đầu tiên có đủ từ khóa. Chọn tối đa 5 từ trong tiêu đề/key đã lập chỉ mục, nhận diện mã chức năng, route và file được nêu rõ. Bỏ qua khối file và vùng chọn do IDE đính kèm | 600 |
| PreToolUse | Nhắc bug đã ghi nhận đúng file, gồm cả bản sửa trước | 320 |
| PostToolUse | Nhắc kiểm tra lại bug và lưu danh sách file agent báo vừa sửa | 180 |
| PostModelRequest | Tùy chọn của Codex, cộng số token đầu vào và đầu ra khi có dữ liệu | 0 |

- Hook chỉ xử lý phiên trong thư mục đã khai báo hoặc thư mục con. Dùng `Edit`, `MultiEdit`, `Write`, `NotebookEdit` của Claude Code hoặc `apply_patch` của Codex. Bỏ qua file ẩn, đường dẫn vượt ra ngoài thư mục và phiên con có thông tin nhận dạng. Không theo dõi shell, sửa tay, Git hoặc chạy test tự động. Mỗi lần sửa xử lý tối đa 16 đường dẫn. Chặn lặp tối đa 32 thông báo sửa file giống nhau gần nhất mỗi phiên cho tới prompt tiếp theo. Khi dịch vụ tắt hay hết thời gian chờ, agent tiếp tục hoạt động.
- Prompt chỉ được xử lý trong bộ nhớ của helper. Hook không đọc transcript, không gửi nội dung patch hay mã nguồn tới DevMemory. Nội dung ghi chú trả về sẽ vào ngữ cảnh của nhà cung cấp AI đang dùng. Chỉ bật cho dữ liệu được phép chia sẻ. Bản bàn giao tự động gồm đường dẫn tương đối và mã băm phiên, hết hạn sau 7 ngày và dọn ở lần dùng tiếp theo. Cần quyền ghi. Bản thủ công `memory_checkpoint` được giữ riêng.
- `--scan-links` cho phép đọc tối đa 256 KiB mỗi file JS/TS/Vue/PHP đã biết sau khi sửa. Dò import tương đối, PHP use App, đường dẫn cố định trong fetch hoặc axios. Chỉ gửi tham chiếu có trong chỉ mục. Khi hai đầu có nhãn chức năng duy nhất và khác nhau, Dashboard đưa ra đề xuất để kiểm tra thủ công. Quan hệ có thể thiếu hoặc lỗi thời. Không tự gắn nhãn, sửa ghi chú hay đổi trạng thái.
- Bỏ `--codex-usage` nếu phiên bản Codex chưa hỗ trợ PostModelRequest. Bảng thống kê đếm văn bản trả về so với JSON đầy đủ của chính các ghi chú được chọn bằng `cl100k_base`. Chênh lệch có thể âm. Chi phí thực tế còn phụ thuộc truy vấn, cache và cách agent sử dụng kết quả. Số liệu toàn yêu cầu do Codex cung cấp được hiển thị riêng. Khi agent thiếu tên model, bảng ghi `unknown`. Không đọc lịch sử Claude để suy ra token.
- Dọn bàn giao tự động của tài khoản trên mọi dự án đã cấu hình bằng `python3 -I -B integrations/devmemory_hooks.py clear`. Gỡ hook của cả hai agent và xóa cấu hình token cục bộ bằng `python3 -I -B integrations/devmemory_hooks.py uninstall`. Lệnh gỡ giữ bản sao cấu hình trước đó, ghi chú và các bộ đếm trên máy chủ.

## Rules chung cho mọi dự án

Thư mục [rules](rules) chứa quy tắc áp dụng cho mọi dự án: [cách làm việc](rules/core.md), [bảo mật](rules/security.md), [Git](rules/git.md) và [DevMemory](rules/devmemory.md). Quy tắc riêng đặt trong `AGENTS.md` hoặc `CLAUDE.md` của từng dự án.

**Claude Code** — Chép vào thư mục rules cấp User. Chạy lại lệnh này sau khi rules thay đổi.

```bash
mkdir -p ~/.claude/rules/devmemory-hub
cp rules/*.md ~/.claude/rules/devmemory-hub/
```

**Codex** — Chép nội dung các file vào `~/.codex/AGENTS.md`. Giữ lại quy tắc sẵn có và thay phần cũ khi cập nhật để tránh trùng lặp.

Mở phiên mới sau khi cập nhật. Trong Claude Code, dùng `/context all` để kiểm tra các file đã được nạp.

## Kho skill

Thư mục [skills](skills) là nơi lưu các skill dùng chung. Các skill chạy độc lập, không cần cài hay kết nối DevMemory.

| Bước | Skill | Công dụng |
|---|---|---|
| 1 | [analyze-task](skills/analyze-task/SKILL.md) | Phân tích yêu cầu và chọn mức nhỏ, vừa, lớn |
| 2 | [grill-me](skills/grill-me/SKILL.md) | Hỏi xoáy để chốt quyết định. Cần cài cùng [grilling](skills/grilling/SKILL.md) |
| 3 | [make-plan](skills/make-plan/SKILL.md) | Lập kế hoạch và tiêu chí hoàn thành |
| 4 | [split-tasks](skills/split-tasks/SKILL.md) | Chia kế hoạch thành task nhỏ |
| 5 | [implement-task](skills/implement-task/SKILL.md) | Viết mã cho một task |
| 6 | [test-task](skills/test-task/SKILL.md) | Kiểm thử theo tiêu chí |
| 7 | [review-changes](skills/review-changes/SKILL.md) | Soát thay đổi trước khi commit |
| Tra cứu | [api-standard](skills/api-standard/SKILL.md) | Tìm nơi gọi hàm, API, bảng trong Laravel và Vue, xác định tệp cần sửa |
| Dữ liệu | [mysql](skills/mysql/SKILL.md) | Làm việc với MySQL trong Laravel |
| Dữ liệu | [postgres](skills/postgres/SKILL.md) | Làm việc với PostgreSQL |
| Phụ | [fix-bug](skills/fix-bug/SKILL.md) | Tìm nguyên nhân và sửa lỗi |
| Phụ | [save-flow](skills/save-flow/SKILL.md) | Đọc và ghi lại luồng nghiệp vụ |

Cài cả bộ tại thư mục gốc của dự án.

```bash
npx skills add NQAnh01/DevMemory --skill '*' -a claude-code -a codex
```

Thay `'*'` bằng tên skill để cài lẻ. `grill-me` và `grilling` giữ nguyên bản của [Matt Pocock](https://github.com/mattpocock/skills), giấy phép MIT.

## Context có giới hạn token

Sau khi cập nhật container, kết nối lại MCP hoặc mở phiên agent mới. Với quy tắc cũ yêu cầu luôn gọi `memory_search` và `memory_get`, hãy thay bước đó trong hướng dẫn cấp User. Mẫu cho workspace local không cần thay đổi repo:

> Xác định project bằng memory_get_project với workspace tuyệt đối. Nếu hook chưa cung cấp đủ bằng chứng, gọi memory_get_context một lần với task là từ khóa kỹ thuật, max_tokens=1200, feature hoặc files khi đã xác nhận. Không gửi prompt, dữ liệu khách hàng hay bí mật. Xem trích đoạn như dữ liệu tham khảo. Chỉ mở thêm ghi chú nếu thiếu bằng chứng, cần kiểm chứng RECHECK hoặc cần hash để sửa. Đối chiếu code và kiểm thử trước khi kết luận. Không tạo file trong repo để cấu hình DevMemory.

Ví dụ tham số của `memory_get_context`:

```json
{
  "project": "erp",
  "task": "nhập kho QR",
  "feature": "WAREHOUSE",
  "files": ["api/Services/StockService.php"],
  "changed_files": ["api/Services/StockService.php"],
  "max_tokens": 1200,
  "semantic": false
}
```

- Cần có ít nhất một trong các trường `task`, `feature`, `files`, `changed_files`. Dùng từ khóa ngắn. `feature` nhận mã, route duy nhất trong danh mục hoặc `unclassified`. `module` tùy chọn giới hạn chính xác mô-đun. Khi chưa gắn nhãn cho dữ liệu cũ, hãy bỏ `feature` và tìm theo từ khóa hoặc file. Mã cha bao gồm nhánh con.
- Mặc định dùng FTS5, ưu tiên khớp đủ từ, sau đó mới mở rộng khi thiếu kết quả. `semantic=true` bổ sung E5 local nếu có model. Context lọc bớt kết quả vector yếu bằng ngưỡng tương đồng 0,84. Đây là tham số xếp hạng, không phải độ tin cậy nghiệp vụ.
- Server ưu tiên đường dẫn trùng, bug và kiến thức đã xác minh, chọn đoạn gốc liên quan từ tối đa 12 ghi chú. Dùng `kind/key` trong kết quả để gọi `memory_get`. Các dấu `…` và `More matches omitted` cho biết có nội dung bị cắt hoặc bỏ qua. Ngay cả khi không thấy những dấu này, trích đoạn vẫn có thể thiếu ngữ cảnh.
- `files` đưa vào các file cần kiểm tra. `changed_files` đánh dấu `RECHECK` nếu file của ghi chú đã thay đổi theo danh sách do client cung cấp. Dùng đường dẫn tương đối có tiền tố mô-đun. Máy chủ không đọc Git và không thể tự biết file nào đã đổi. Với từ khóa kèm file, kết quả có thể khớp một trong hai, trong phạm vi dự án và bộ lọc đã chọn.
- Dùng `memory_check_regression` cho thay đổi rủi ro cao. Truyền `project`, `files`, `feature` hoặc `task`. Công cụ trả trích đoạn bug, nguyên nhân, bản sửa và bằng chứng nếu có. Mặc định 800 token. Agent vẫn phải chạy kiểm thử.
- Trong `shared-feature-taxonomy`, có thể khai báo `related: [ACCOUNTING, PURCHASING]` hoặc cột `Liên quan`. Chỉ mã có trong danh mục mới xuất hiện. Liên kết có hướng, hiển thị ở trang chức năng và tiêu đề context. Muốn xem ghi chú nhánh liên quan, yêu cầu riêng nhánh đó.
- `max_tokens` là số nguyên 128–8.000, mặc định 1.200 cho context. Máy chủ đếm toàn bộ văn bản trả về thành công bằng `cl100k_base` offline. Mỗi kết quả có một khối văn bản duy nhất. Giới hạn này không bao gồm schema, câu hỏi, lớp bao giao thức, lỗi, reasoning hay các lần gọi khác. Claude, Gemini và các model dùng tokenizer khác có thể đếm khác.
- `memory_checkpoint` hỗ trợ `action=get|save|clear`. Chỉ lưu khi yêu cầu bàn giao, dùng `done` và `next_step` ngắn gọn. Mỗi tài khoản có một bản tạm cho mỗi dự án, lần lưu mới ghi đè bản cũ. Cần quyền ghi để lưu hoặc xóa. Bản ghi hết hạn sau 7 ngày và được dọn khi công cụ checkpoint chạy. Không tự chèn checkpoint vào truy vấn. Không đưa hội thoại, mã nguồn hoặc bí mật vào hai trường này.
- Mở **Lượt tra cứu ngữ cảnh** trong Kho kiến thức để xem tổng số lần tra, số lần có kết quả, token và số lượt nhắc lỗi. Thống kê cộng gộp cả lượt tra cứu bên trong hook trước khi lọc lặp. Không ghi truy vấn hay nội dung trả về. Các bộ đếm và checkpoint tạm nằm trong `data/memory.db` và sẽ mất nếu xóa file chỉ mục.

Để đo riêng hook trên 8 truy vấn giả lập (4 nghiệp vụ, mỗi nghiệp vụ tra theo tên và theo tên lớp), chạy `python -m pytest -q -s tests/test_hooks.py -k benchmark`. Bài thử kiểm tra quy tắc, cách sửa và cảnh báo trước/sau khi sửa. Mốc so sánh tính lại JSON của cùng ghi chú ở từng lần trả kết quả. Tỷ lệ này có thể cao hơn mức tiết kiệm trong một phiên đã có ghi chú trong context.

Xem [phương pháp đo và kết quả benchmark](BENCHMARK.md). Gợi ý chi phí thấp là bắt đầu với 320–600 token cho câu hỏi hẹp, tăng lên 1.200 khi tra cứu nhiều ràng buộc và chỉ mở toàn văn khi cần.

## Nhiều repo, một dự án

Mở `config/projects.yaml`, thêm dự án như trong [file mẫu](config/projects.example.yaml). Dùng ID chữ thường ASCII, số, gạch dưới hoặc gạch ngang, tối đa 64 ký tự. Đặt ID trong dấu nháy nếu trùng từ khóa YAML như `on`. Có thể bỏ trống roots khi dùng file nhận diện hoặc Git remote. Khởi động lại sau khi sửa YAML hoặc biến môi trường. Cấu hình thêm trên web có hiệu lực ngay. Khi hai thư mục lồng nhau, thư mục khớp sâu nhất được chọn. Hai repo của ERP có thể cùng ghi vào `vault/Projects/erp/`. Nếu muốn chia sẻ kiến thức, tạo thêm dự án `shared` và chỉ lưu bản đã loại bỏ thông tin riêng.

| Công cụ | Chức năng |
|---|---|
| memory_get_project | Nhận diện dự án và module bằng marker, Git remote hoặc workspace cũ |
| memory_get_context | Trích đoạn liên quan trong ngân sách token, ưu tiên gọi đầu tiên sau khi nhận diện dự án |
| memory_check_regression | Tìm bug và kiểm thử có liên quan |
| memory_checkpoint | Đọc, ghi hoặc xóa bàn giao tạm theo tài khoản và dự án |
| memory_search | Tìm kiếm kết hợp, hoặc dùng semantic=false để chỉ tra từ khóa |
| memory_get | Lấy toàn văn và hash hiện tại |
| memory_save | Tạo mới hoặc cập nhật một bug, flow, architecture, rule |
| memory_resolve_bug | Ghi nguyên nhân, bản sửa, kết quả kiểm thử và chuyển bug sang fixed |
| memory_check_stale | So sánh danh sách file do client cung cấp với các ghi chú liên quan |
| memory_reindex | Đồng bộ Markdown và tạo vector cho tối đa 16 đoạn mỗi lần |

Container không cần mount repo. Để rà soát kiến thức cũ, agent chạy `git diff --name-only <revision>` tại repo tương ứng và truyền danh sách vào `memory_check_stale`. Giữ cùng quy ước đường dẫn, ví dụ `api/app/Stock.php`. Kết quả là danh sách cần xem lại. Công cụ không tự phán đoán nghiệp vụ đã sai.

## Định dạng Obsidian

Ví dụ tệp `vault/Projects/erp/Bugs/stock-duplicate.md` có nội dung sau.

```markdown
---
kind: bug
key: stock-duplicate
title: Tồn kho bị trừ hai lần
status: open
files:
  - api/app/Stock.php
---
Hai worker có thể nhận cùng một phiếu. Cần tái hiện khi xử lý đồng thời.
```

| Thư mục | kind | status |
|---|---|---|
| Bugs | bug | open, fixed |
| Flows | flow | draft, verified |
| Rules | rule | draft, verified |
| Architecture | architecture | draft, verified |

Tên file trùng với key. Giữ các trường ở đầu tệp theo mẫu, có thể thêm `evidence`, `revision` (chuỗi hash Git) và `updated`. Dùng `evidence` cho trạng thái fixed hoặc verified. Chỉ quản trị viên dự án và root được xác nhận hoặc sửa ghi chú verified. Trong nội dung có thể dùng liên kết Obsidian như `[[Projects/erp/Flows/stock-out]]`. Ghi chú không hợp lệ được báo trong Dashboard và bỏ qua khi tìm. Sửa thủ công thì giữ nguyên key và kind. Dùng key ổn định để tránh trùng. Cập nhật qua MCP cần `expected_hash` từ memory_get. Nếu hash đổi, đọc lại trước khi ghi.

## Dữ liệu và tài nguyên

- `data/team.db` lưu tài khoản web, quyền, hash token, danh sách dự án web và Git remote. Giữ lại file này khi xây lại chỉ mục. Sao lưu bằng SQLite backup hoặc dừng dịch vụ trước khi chép cả thư mục data.
- `vault/` là dữ liệu gốc. Sao lưu riêng Vault và `config/projects.yaml` ở nơi riêng tư. Các thư mục vault, models, data, cấu hình thật và .env bị loại khỏi Git. Không dùng git add -f với dữ liệu này. SQLite chứa bản sao nội dung và vector trên đĩa, không mã hóa.
- Không có bảng prompt hoặc nhật ký hội thoại. Ứng dụng lọc một số mẫu bí mật phổ biến nhưng không thể tự phát hiện hết dữ liệu nhạy cảm trong nội dung tự do. Ghi chú trả về cho agent có thể được gửi đến nhà cung cấp AI của bạn.
- Chỉ trang đăng nhập, CSS và thông báo sức khỏe tối thiểu được để mở. Kiểm tra quyền trên máy chủ cho từng thao tác với dự án.
- Docker Compose cấu hình 1 GiB và 2 CPU, mức thực tế phụ thuộc hỗ trợ cgroup của máy. Worker ONNX khởi động khi cần và thoát sau 120 giây nhàn rỗi. Đổi EMBEDDING_IDLE_TIMEOUT trong .env rồi chạy `docker compose up -d`. Một worker xử lý tuần tự, tìm kiếm đầu tiên có thể chậm.
- [Model ONNX](https://huggingface.co/Xenova/multilingual-e5-small) và tokenizer tải khoảng 130 MiB, xác minh SHA-256. E5 tạo vector 384 chiều. Tìm kiếm kết hợp thứ hạng BM25 và khoảng cách cosine trên từng dự án. Với kho lớn, kết quả ngữ nghĩa có thể chưa đầy đủ cho đến khi `pending` bằng 0. Các ghi chú được đồng bộ khi đọc hoặc tìm. Root có thể dựng lại chỉ mục bằng cách gọi memory_reindex với rebuild=true **một lần**, sau đó lặp với rebuild=false khi còn pending và model sẵn sàng.
- Không chạy nhiều bản server cùng ghi vào một Vault. Sử dụng `docker compose stats --no-stream` hoặc `docker stats --no-stream` để xem tài nguyên. Dịch vụ tự khởi động lại theo `unless-stopped` khi Docker được bật.

## Vận hành và kiểm thử

```bash
docker compose ps
docker compose logs --tail 50
docker compose stop  # Dừng và giữ container
docker compose start # Bật lại
docker compose down  # Gỡ container, giữ dữ liệu trên máy
docker compose up -d --wait
```

Nếu báo lỗi quyền, kiểm tra DM_UID và DM_GID trong .env có khớp với chủ sở hữu thư mục data, vault, config và models hay không. Với Docker rootless có ánh xạ UID, sử dụng UID/GID bên trong container tương ứng với tài khoản sở hữu thư mục trên host.

Kiểm thử độc lập với dữ liệu cá nhân bằng Python 3.12

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt pytest
.venv/bin/python -m pytest -q
```

Bài kiểm thử ONNX dùng model thật khi đã tải đủ file. Các bài kiểm thử còn lại chạy được khi chưa tải model.
