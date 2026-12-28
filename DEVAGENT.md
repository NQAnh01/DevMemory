# DevAgent

Chọn Standalone để điều phối trên máy cá nhân hoặc MCP để dùng bộ nhớ và quyền truy cập của nhóm.

## V3.6 · chạy test sau khi đóng task

Nâng cấp bằng `python3.12 scripts/ai_hub.py install --agent standalone` từ checkout đã có bản mới.
Không cần server. Giữ thư mục state, image Docker local và bằng chứng QA gốc. Mở lại IDE sau khi cài.
Các lệnh sau chạy từ đúng project hoặc thêm `--root /absolute/project` trước tên lệnh.

~~~bash
devagent memory --feature inventory
devagent memory --path app/Order.php
devagent test RUN_ID
devagent test RUN_ID --original
devagent test RUN_ID --failed
devagent test --affected
devagent test --affected --path app/Order.php
devagent test --all
devagent test history
devagent today
~~~

- Dùng ID đầy đủ từ memory hoặc status. Có thể dùng số ticket như 1863 nếu khớp một tiêu đề duy nhất. Các suite được lấy từ run Managed đã hoàn thành, review APPROVED và còn receipt hợp lệ. Native và phiên phân tích không tạo suite được chứng nhận. Mỗi lệnh chỉ xét root đã chọn. Với hai repo, chạy ở từng root. Kết quả không bao gồm integration liên repo.
- Mặc định --current chạy input từ ổ đĩa, bao gồm local edits. Test source phải khớp hash đã duyệt. Nếu chưa áp patch, current có thể FAIL ngay cả khi --original PASS. Bản gốc dựng từ proposal và các input bất biến đã kiểm hash. Thiếu input chưa được lưu, test đã thay đổi, receipt sai hoặc image không có sẵn thì BLOCKED. Không tải image hoặc dùng DB làm việc. Không tự chuyển mode, cấp approval, sửa code hoặc sửa test.
- --failed chỉ chọn ID lỗi của lần full FAIL gần nhất trong cùng mode (lần full mới nhất phải FAIL). Runner có thể chạy thêm regression bắt buộc. PASS một phần không thay cho full. --all chỉ chạy suite đã đăng ký. --affected so với manifest candidate đã duyệt của từng suite, cộng đường dẫn chỉ định, tra cạnh tĩnh. Khi không chắc chắn có thể chạy dư. Không đảm bảo bao phủ dependency động, nên chạy --all khi cần xác minh đầy đủ.
- Mỗi attempt có nonce mới và RETEST.json, RETEST.md, ảnh nếu có, trong reports của run ở thư mục retests riêng. Lịch sử báo INCOMPLETE nếu tiến trình bị ngắt. Kiểm tra container tồn trước khi thử lại. Mã thoát 2 cho FAIL, BLOCKED hoặc NOT RUN. Không dùng kết quả retest thay cho review, kiểm toán hoặc bằng chứng integration.
- memory chỉ gợi ý theo project, title và đường dẫn. Không thừa kế approval, scope hoặc quyết định. Kiểm tra lại các phần thay đổi. brief tái sử dụng vị trí dòng giữa task cùng project khi hash và truy vấn khớp. today dùng ngày local, chỉ tính token JSON và chi phí từ ledger của DevAgent. Không suy ra số dư tài khoản từ dữ liệu đó.
- Các run trong cùng root không được claim, submit hoặc mở Native trên file đã có phiên giữ chỗ. Cả apply và stage đều kiểm tra. Vùng khác nhau cùng file vẫn chặn. Không bảo vệ khỏi IDE hoặc tiến trình khác ghi trực tiếp.

### Kết nối CLI và ngân sách

~~~bash
devagent budget
devagent connections
devagent quota
devagent connect codex
devagent connect antigravity
devagent connect opencode
~~~

Ba lệnh đầu chỉ đọc local. Các lệnh connect yêu cầu terminal và xác nhận đường dẫn executable.
Thêm --login nếu muốn đăng nhập bằng CLI chính thức. Không nhập key vào chat.
Codex dùng `codex login` và `codex login status`, Antigravity dùng `agy login` và `agy login --status`,
OpenCode dùng `opencode auth login` và `opencode auth list`. Thành công khi liệt kê không chứng minh
tài khoản hay model hoạt động. Các lệnh login/status có thể liên hệ nhà cung cấp. DevAgent chạy
từ thư mục tạm và không truyền nội dung dự án. Xem trạng thái xác thực bằng connect khi cần.
Đăng nhập không cấp quyền dispatch và không tạo quota mới. Khi quota chưa xác minh, hiển thị UNKNOWN.
Các adapter không gửi prompt hoặc tự chuyển nhà cung cấp. Tài khoản Codex/Antigravity vẫn dùng qua IDE của Anh.

Với daily=0, gateway chặn cả discovery, probe và inference qua API bên ngoài, kể cả model gắn nhãn free.
Chỉ chấp nhận endpoint local 127.0.0.1 hoặc ::1 đã gắn nhãn free. Không trỏ vào proxy tính phí.
Cấu hình budget có sẵn không bị đổi. Hãy kiểm tra budget trước vì IDE, proxy local hoặc CLI độc lập
có thể dùng credit riêng ngoài kiểm soát của DevAgent.

## Standalone V3.5 · tiếp tục nhanh

Cập nhật từ checkout đã có V3.5 bằng `python3.12 scripts/ai_hub.py install --agent standalone`.
Giữ state. Mở lại IDE. Trong VS Code Codex gọi `$dev`, Antigravity dùng `/dev`.
Ví dụ “Tiếp tục task đã chọn, Balanced. Sau khi tôi duyệt, code, viết TC, chạy QA cách ly và báo cáo”.
Một agent IDE chính, không gọi thêm provider mặc định. Mở từng root riêng.

~~~bash
devagent tasks
devagent continue
devagent brief ID --find reserve --profile balanced
devagent brief ID --path app/Order.php --line 42 --profile deep
devagent check ID
devagent watch ID
~~~

- `devagent` và `devagent menu` mở menu terminal tương tác (↑ ↓ Enter, 1–6, q/Esc). Mục tạo task chỉ khởi tạo state. IDE dùng `menu --plain`. `continue` chỉ đọc, không resume phiên paused. Nếu không truyền ID cho continue/check/watch thì phải có đúng một phiên mở.
- `brief` dùng snapshot hiện tại của checkout, không phải patch đề xuất. Tìm chuỗi phân biệt hoa thường trong file source hỗ trợ. Cache SQLite ngoài project lưu dòng khớp theo task, path, hash và truy vấn. Dùng `--page N`. Eco/Balanced/Deep lần lượt lấy ±2/5/12 dòng và 3/6/12 kết quả mỗi trang. Mặc định Balanced theo lệnh. `--since CURSOR` chỉ khi còn giữ kết quả cũ. Khi đổi phiên chat, bỏ cursor.
- Đọc thêm khi thiếu bằng chứng. Xem skipped_count, truncated, next_page, kiểm tra rules, contract, caller và luồng động. Lệnh tìm toàn root bỏ qua file trên 2 MiB, nhị phân hoặc có dấu hiệu bí mật. Đọc đoạn theo line sau khi xác minh an toàn. Không gửi bí mật. Không dùng kết quả tìm kiếm để thay Gate. `usage ID` và dashboard đo JSON của workflow theo cl100k, không đo quota IDE.
- `doctor` không có --run vẫn kiểm snapshot. `check ID` tương đương `doctor --run ID`. Lệnh chẩn đoán có blockers hoặc native-check có scope_errors trả mã 2. Mã 0 không chứng minh test PASS hoặc đã duyệt. Kiểm tra verdict và approval riêng.
- Sau hai gate và xác nhận thủ công, IDE dùng `devagent --compact submit ID --auto-qa` với action submit, giữ envelope và lease như cũ. Tự chạy QA khi nộp task cuối, không tự gọi model viết code, review, apply hoặc commit. Nếu bị ngắt, đọc lại state và đối soát trước khi chạy tiếp. Kết quả ngoài Managed không được chứng nhận.
- Cặp đã link cần `native ID V --file /outside/web.json --peer-version W --peer-file /outside/api.json`. `native-check ID` từng root. `native-close ID V --peer-version W` có thể thêm --file và --peer-file làm evidence. Root không sửa ghi NOT RUN. Chuyển state trong một transaction, không rollback file của IDE.
- Trở lại bằng `managed ID V` (cặp thêm --peer-version W). Chỉ sau native-close đúng candidate hoặc khi chưa sửa gì. Nếu cặp V3.4.1 lệch mode, chạy từ phía Native, phía Managed phải còn Phase 1 chưa duyệt, chưa sửa. Xác nhận baseline mới đồng nghĩa tự chịu trách nhiệm review thay đổi Native trước đó. Lưu lịch sử, mở lại quyết định mất căn cứ và các quyết định phụ thuộc. Duyệt lại từ Phase 1, không kế thừa QA hoặc cấp quyền apply cho thay đổi cũ.

## Antigravity Standalone

Cần Bash, Python 3.11+ và venv hoặc uv trên Linux/macOS. Dừng các worker đang chạy rồi cài một lần từ repo DevMemory trên branch `feature/agents`.

```bash
./devagent.sh install
```

Script sao lưu và dọn các bản AI Hub global cũ được nhận diện ở đường dẫn mặc định (kể cả Codex và Claude), tạo lại môi trường riêng, cài 5 workflow và thêm PATH cho Bash/Zsh. Dùng `./devagent.sh install --dry-run` để xem trước. Giữ bản sao trong `~/.config/ai-hub/backups/`. Nếu muốn giữ cả các tích hợp AI Hub cũ, dùng `python3.12 scripts/ai_hub.py install --agent standalone` và tự cấu hình PATH.

Mở lại terminal và IDE. Gõ `/dev` để xem menu, hoặc nói yêu cầu trực tiếp. Không cần mở trình duyệt, chạy DevMemory Server hay kích hoạt venv.

| Lệnh IDE | Cách dùng |
|---|---|
| `/dev` | Ví dụ `/dev Sửa lỗi đăng nhập khi hết hạn phiên` |
| `/dev-plan` | Phân tích, hỏi thêm, lập kế hoạch |
| `/dev-review` | Review thay đổi và đề xuất kiểm thử |
| `/dev-status` | Tiến độ, lịch sử, usage hoặc tiếp tục phiên |
| `/dev-settings` | Xem cấu hình và hướng dẫn mở cài đặt terminal |

Dùng `/dev fix` hoặc `/dev resume ID`. Sandbox tự chạy cũ đã dừng. Những alias như `/dev-fix` đã được thu gọn. Workflow riêng đã sửa được giữ nguyên nên danh sách thực tế có thể dài hơn.

### Standalone v3 · nâng cấp và giới hạn

Chỉ dùng từ repo DevMemory sau khi tự review và cập nhật source. Dừng worker cũ, chạy
`./devagent.sh install --dry-run`, kiểm tra danh sách tích hợp global bị ảnh hưởng rồi
`./devagent.sh install` nếu đồng ý. Muốn giữ các tích hợp khác, dùng đường cài riêng ở trên.
Không còn tự pull qua update. Giữ bản sao ~/.devagent/data và manifest trước khi nâng cấp.
Phiên cũ xem được qua status/history tại đúng root, không tái sử dụng lease hoặc phê duyệt cũ.
Không sửa DB bằng tay. Không tự cài, bật model, gọi API hay release từ workflow.

Mở terminal tại root đã chọn hoặc đặt `devagent --root /absolute/path` trước lệnh con.
Không dò repo cha. Project không có Git vẫn chạy được workflow. Với repo Git thông thường,
dùng `devagent local status`, `local diff`, `local staged`, `local history`. Không có
đường truyền lệnh Git tùy ý. Tự review và tự commit/push. Không có quyền thay branch,
merge hoặc phát hành. Chỉ dùng với máy, project, image và cấu hình Git tin cậy.
Các lệnh không kiểm soát plugin IDE, terminal khác hay tiến trình cùng tài khoản.

### Nâng cấp V3.3

Dùng protocol 6. Dựng lại cả hai image offline trước khi chạy. Mỗi nhận định discovery trỏ đến chỉ số facts từ 0. Khi mở lại, nêu lý do
và trích dẫn dòng mới liên quan. Mỗi AC chỉ có một loại coverage và một scenario riêng.
Gắn invariants cho từng AC regression. Phân loại cả test gián tiếp bằng regression_files
hoặc excluded_tests kèm lý do duyệt. Chỉ chọn cleanup=fixture-only với fixture không lưu
dữ liệu bền. Chạy case regression trên snapshot gốc và candidate ở hai container riêng.
Runner mẫu nhận add (hai số nguyên), legacy (constant), reserve (tồn ban đầu và dãy đơn)
và read heading (h1 đến h6). Retry chỉ hỗ trợ reserve với đơn lặp trong bộ nhớ.
Kiểm tra DB hoặc hành vi khác cần adapter đã kiểm chứng, thiếu thì BLOCKED.
Unittest mẫu chỉ nhận dạng trực tiếp self.assertEqual(hàm_dự_án(...), hằng_số)
trên một dòng. Kiểm tra cấu hình runner tĩnh, tự đối chiếu đường dẫn động trước khi duyệt.
Bộ lọc bảo thủ có thể chặn cả sửa đổi hợp lệ về nhánh, lời gọi hoặc định dạng. Dừng để
review thủ công. Xác nhận local không xác thực danh tính. Policy independent chặn từ approve.
Tránh ghi đồng thời khi apply/stage vì khóa thư mục chỉ phối hợp các CLI cùng tuân thủ.
Sau khi ghi bị ngắt, kiểm tra status, diff, staged và nội dung thực trước khi tự chạy
devagent local reconcile-write ID VERSION. Lệnh này ghi nhận đã đối soát, không tự ghi lại hay hoàn tác.


Run giao thức cũ chỉ để đọc. Giữ dữ liệu cũ, tạo run mới và duyệt lại trước khi ghi.
Nếu QA bị ngắt, kiểm tra container trước khi người dùng chạy `devagent reconcile ID VERSION`.
Chạy lại toàn bộ QA sau đối soát. Chỉ adapter Python mẫu hỗ trợ regression unittest phù hợp.
Thiếu adapter, bằng chứng audit hoặc xác thực reviewer độc lập theo policy thì BLOCKED.

### V3.4.1 · tiếp tục phiên đang dở

Managed là mặc định. IDE điều phối, QA tự chạy khi chọn --auto-qa. Cài từ checkout đã cập nhật theo hướng dẫn
Standalone bên dưới. Không xóa state hoặc sửa SQLite. Trong từng root thực, xem ID và version mới nhất.

~~~bash
D="$HOME/.devagent/bin/devagent"
"$D" --root /work/web status
"$D" --root /work/web doctor --run WEB_ID
"$D" --root /work/api gate-check API_ID
~~~

- `doctor --run` kiểm tra snapshot, mode, quyết định, gate, pairing và khả năng QA của
  plan hiện có. `gate-check ID` không gọi Docker. `qa-check ID` kiểm tra image và audit,
  chưa chạy testcase. Xem mảng blockers dù CLI đọc thành công.
- `promote ID VERSION` chuyển phiên phân tích sang dev sau xác nhận, giữ ID, lịch sử,
  nguồn gốc và quyết định. Nếu có hai phiên độc lập chưa triển khai, chỉ cần
  `"$D" --root /work/web link WEB_ID WEB_VERSION /work/api API_ID API_VERSION`.
  Lệnh này đồng thời chuyển cả hai sang dev và ghi hai version trong một transaction.
  Cần baseline khớp, hai root riêng và câu trả lời trùng ID nhất quán. Không link lại cặp
  đã có từ recover. Đọc status cả hai sau thay đổi. Không kế thừa quyền duyệt hoặc offload.
- `revise ID VERSION` rút plan chưa triển khai để lập lại, kể cả khi đã approve nhưng
  chưa claim. `refresh ID VERSION` cho phép đối soát drift trước khi code, hiển thị
  danh sách thay đổi, kiểm lại trích dẫn quyết định, đặt baseline mới và yêu cầu Gate 1
  lại. Nếu căn cứ trả lời đã thay đổi thì làm rõ conflict qua reopen. Không refresh để
  bỏ qua thay đổi chưa hiểu. Plan của peer đã duyệt cần đối soát và duyệt lại khi hash đổi.
- `submit ID --file /work/notes/request.json` dùng cùng envelope version/action/summary/data
  như stdin. Có thể lặp --file theo thứ tự để ghép các đoạn byte của một JSON duy nhất.
  Giới hạn 16 MiB tổng và 32.768 ký tự mỗi trường Text. Đặt JSON bên ngoài source, không
  để bí mật trong payload. `plan-check ID --file /work/notes/draft.json` thử trên bản sao
  với plan, envelope action plan, hoặc object có cả context và plan. Kiểm tra nháp
  không thay version, không lưu gate. Cần submit context, plan và approve thực.
- Impact yêu cầu bằng chứng ở các root và hàng xóm trực tiếp, rule/index và liên kết động.
  Trong context, dependency gián tiếp có thể có trích dẫn hoặc mục indirect theo đường dẫn,
  giá trị bắt đầu bằng `impact:` hay `unrelated:` kèm lý do ít nhất 12 ký tự. Dynamic edge
  vẫn cần resolutions. Agent và người duyệt kiểm tra lại nghiệp vụ.
- `regions` nhận [start,end] hoặc nhiều khoảng tăng dần không chồng lấn, ví dụ
  `{"app/Order.php":[[10,12],[52,55]]}`. Task cùng file phải khai báo needs tất cả
  task trước cùng file, giữ số dòng và nộp bản cộng dồn. Đổi call/flow trong vùng cần
  duyệt trước có thể ghim **nguyên văn** thay thế theo dòng đầu, ví dụ
  `"replacements":{"app/Order.php":{"10":"    runNew();\n"}}`. Đó là ngoại lệ hẹp
  cho guard cấu trúc, vẫn kiểm ngoại vùng, EOL, format, invariant. Nếu diff mơ hồ thì dừng.

#### Business AC và nhiều suite

Khi có suites, AC mô tả nghiệp vụ tự nhiên. Mỗi AC thuộc đúng một task và có thể có
nhiều TC, nhiều loại coverage. Những trường plan khác vẫn bắt buộc như mẫu cũ. Ví dụ
một phần plan, thay image bằng ID Docker đã kiểm tra.

~~~json
{
  "ac": {"AC-1":{"given":"Có đơn chờ","when":"Xử lý đơn","then":"Ghi nhận đúng một lần","coverage":["normal","regression"]}},
  "new_tests":["tests/NewTest.php"],
  "regression_files":["tests/OldTest.php"],
  "suites":[{
    "id":"backend","kind":"FUNC-ONLY","image":"sha256:<64 hex>",
    "inputs":["app/Order.php","tests/OldTest.php","tests/NewTest.php"],
    "tests":["tests/OldTest.php","tests/NewTest.php"],
    "cases":[
      {"id":"TC-1","ac":"AC-1","category":"normal","input":"tests/NewTest.php::testOnce","action":"phpunit","expected":"PASS"},
      {"id":"TC-2","ac":"AC-1","category":"regression","input":"tests/OldTest.php::testKept","action":"phpunit","expected":"PASS"}
    ]
  }]
}
~~~

Đưa file test mới vào discovery roots, inputs và task regions [1,0]. Khóa đặc tả TC
trong plan, viết source mới và nộp đúng TC ở Phase 2. Không ghi đè regression cũ.
Mỗi suite dùng một họ runner, mỗi file test thuộc một suite. Tổng hợp inputs từ tất cả
suite. Giới hạn 64 MiB/20.000 input áp riêng từng suite. Với UI đặt kind tổng là
UI-CHANGE. Các AC chung ở hai repo dùng cùng ID và cùng then nghiệp vụ, còn expected
của TC có thể khác. Contracts JSON được so sánh theo cấu trúc. Văn bản thường phải khớp.
Xem ví dụ đầy đủ tại tests/test_standalone_modes.py. Preflight kiểm tra image, method,
cleanup và khả năng audit trước khi approve các plan suites, phpunit hoặc vue.
Không gán N/A cho kiểm tra thật sự cần chạy. Nếu thiếu khả năng xác minh thì BLOCKED.

Review policy local cần người dùng xác nhận qua terminal. Với session, cho phiên chỉ đọc
xem bản diff và evidence. Người dùng chạy `review ID VERSION TASK accept --assessment /work/notes/review.json`.
JSON phải có đúng receipt và candidate đang review, decision là accept và findings
ít nhất 12 ký tự. File là lời xác nhận có ràng buộc phiên bản, không xác thực danh tính.
Policy independent vẫn BLOCKED nếu cần xác thực độc lập. Không tự hạ policy.

#### Native · chỉ khi người dùng chủ động chọn

Native cho phép IDE sửa trực tiếp, không cấp approval Managed và không giữ quyền tự động
điều phối Model Hub. Giữ nguyên các rule và cấu hình. Chỉ dùng trước khi triển khai,
hết câu hỏi mở và baseline khớp. Cặp đã link phải chuyển mode cùng nhau, không có atomic apply.
Lệnh native cho xem phạm vi, lưu bản gốc của file được phép vào state cá nhân ngoài
project, tối đa 16 MiB. Đừng đưa dữ liệu nhạy cảm vào phạm vi này.

~~~json
{"intent":"Sửa nhãn","preserve":"Giữ nguyên tính toán","regions":{"Panel.vue":[12,12]},"cases":{"TC-1":"Đã lưu"}}
~~~

~~~bash
"$D" --root /work/web native WEB_ID VERSION --file /work/notes/scope.json
"$D" --root /work/web native-check WEB_ID
"$D" --root /work/web native-check WEB_ID --file /work/notes/evidence.json
"$D" --root /work/web native-close WEB_ID NEW_VERSION --file /work/notes/evidence.json
~~~

IDE thực hiện code và test giữa native và native-check. File evidence tùy chọn có dạng
`{"candidate":"<hash từ native-check>","cases":{"TC-1":{"argv":["runner"],"stdout":"...","exit":0,"actual":"Đã lưu"}}}`.
native-check kiểm tra thay đổi **sau khi ghi**, chỉ đối chiếu file trong manifest,
không giám sát index, Git, metadata, vùng loại hoặc lệnh IDE. Không ngăn được IDE ghi
sai. Phải tự review diff. Không có bằng chứng thì NOT RUN, bằng chứng do IDE cung cấp
chỉ là UNVERIFIED hoặc FAIL. native-close lưu NATIVE_REPORT.json, không tạo receipt
hoặc quyền apply/stage, không tự rollback. Managed chỉ nhận baseline đã đối soát, không chứng nhận patch Native.

### V3.4 · khôi phục ngữ cảnh, dự án lớn và hai repo

Cài từ checkout đã áp dụng patch bằng `python3.12 scripts/ai_hub.py install --agent standalone`
rồi chạy `python3.12 scripts/ai_hub.py status --agent standalone`. Xử lý xung đột bản cài
trước khi tiếp tục. Trình cài này giữ các tích hợp khác. Trong VS Code, Codex có thể đọc
`~/.devagent/skills/dev/references/standalone.md` và gọi CLI cùng máy, cùng HOME.
Kiểm tra đường dẫn khi dùng WSL hoặc Remote SSH. Từ V3.4, install --agent standalone
cài thêm năm skill vào ~/.agents/skills. Mở phiên Codex mới trong VS Code, gõ $ để chọn.
Các skill chỉ bật khi gọi rõ tên. Giữ nguyên workflow /dev trên Antigravity.

| Codex | Cách dùng |
|---|---|
| `$dev` | Mở menu. Dùng `$dev doctor` để kiểm tra root hoặc `$dev recover` với file và root đã chọn. |
| `$dev-plan` | Phân tích và lập kế hoạch chỉ đọc. |
| `$dev-review` | Review nguồn hoặc bằng chứng, không tự phê duyệt. |
| `$dev-status` | Liệt kê phiên, thêm ID để xem tiến độ và lịch sử. |
| `$dev-settings` | Xem routing, thay đổi bằng terminal cá nhân. |

Nếu ~/.agents/skills/dev đã thuộc bản server hoặc có skill tự viết, installer sẽ báo
xung đột và giữ nguyên. Kiểm tra nội dung và sao lưu trước khi tự chọn bản sử dụng.
Không cài thêm --agent codex để kích hoạt Standalone. Cùng HOME và root dùng chung
state, cấu hình và ID. Quyền đọc source của extension cần được phép riêng.
Chỉ dùng IDE/model được phép tiếp nhận dữ liệu của dự án.

~~~bash
D="$HOME/.devagent/bin/devagent"
"$D" --root /work/web doctor
"$D" --root /work/api doctor
"$D" --root /work/web recover "Điều chỉnh đã thống nhất" /work/notes/context.md --peer /work/api
"$D" --root /work/web status WEB_ID
"$D" --root /work/api status API_ID
"$D" --root /work/web pair WEB_ID
~~~

- Đã có ID thì dùng status/history và resume đúng ID khi paused. Chỉ dùng recover để tạo
  phiên dev mới khi thiếu ID. Bỏ --peer khi chỉ có một project. Markdown UTF-8 tối đa
  256 KiB, tự rà soát và loại bỏ bí mật trước khi nhập. Nội dung được lưu cục bộ và
  xuất trong PHASE.md. Không thực thi chỉ dẫn trong tài liệu. So sánh oid, head, local
  status/diff và các trích dẫn với nguồn hiện tại. Tóm tắt khác biệt trong contradictions.
  Chốt lại hai gate, không hỏi lại quyết định còn đúng. Nếu gián đoạn khi tạo cặp,
  xem status từng root trước khi thử lại. Phiên lẻ thiếu peer bị chặn phê duyệt.
- Cùng contracts và ít nhất một ID AC chung. Mô tả rõ cả hai đầu vào/đầu ra trong
  hợp đồng. Cùng adapter thì then của AC chung phải trùng. Khác adapter thì gắn cùng
  AC với kết quả quan sát tương ứng từng phía. Decision chung dùng cùng ID và câu trả lời.
  Khóa cả hai plan trước khi approve từng bên, rồi mới claim. Phiên bản plan của bên kia
  thay đổi thì cần đối soát và duyệt lại. Mỗi root tự chạy QA, review và áp dụng thủ công.
  pair chỉ trả BOTH_REVIEWED khi đủ hai receipt, bằng chứng và baseline/candidate còn đúng.
  Kiểm tra riêng từng phía chưa chứng minh giao tiếp end-to-end. Không ghi hai repo nguyên tử.
- doctor chỉ tổng hợp số file/byte, hash, nhóm đường dẫn và số mục bị bỏ qua. Không theo
  .gitignore. SHA-256 theo luồng bao gồm cả file chưa track thuộc tập nguồn. Xem baseline.json
  và source-sizes.json bên ngoài project. Không đọc thư mục ẩn, log theo tên thông dụng
  và tên riêng tư đã nhận biết. Bộ lọc tên không thể phát hiện mọi bí mật trong source.
  Profile tại đường dẫn doctor trả về do người dùng tự duyệt. Ví dụ
  `{"public/build":"generated by the reviewed UI build"}`. Chỉ cho phép public/build,
  public/dist, storage/framework/cache, storage/framework/views, bootstrap/cache, coverage
  với lý do cụ thể. Không bỏ cả public, storage, database hay docs. Không sửa, test hoặc
  tuyên bố bảo vệ nội dung bị loại. Đổi profile làm lệch baseline. Không di chuyển source
  sang workspace khác để qua gate. File phân tích tĩnh trên 512000 byte cần đối chiếu thủ công.
  Quét toàn bộ vẫn tốn I/O. Không có giới hạn tổng 64 MiB cho manifest.

### Adapter QA bổ sung

V3.4.1 cần dựng lại image PHP và Vue từ script cùng phiên bản. PHP boot Laravel Application với DB SQLite RAM, cache array, QueueFake và MailFake, không nạp provider hay kernel của project. Vue dùng esbuild và compiler-sfc với module con đã duyệt, script thường hoặc setup, JS/TS và CSS. Không hỗ trợ plugin tùy ý, Sass hoặc cấu hình Mix của project.

Chỉ dựng từ dependency đã rà soát, không có credential, trên Debian amd64 có Docker local.
Không dùng container làm việc, .env, DB thật, script Composer/npm của project hay mount host.
Dùng ID sha256 trả về làm image của plan. Chọn cleanup fixture-only nếu thực sự không có
storage bền. Giữ yêu cầu audit. Chưa có bằng chứng bắt buộc thì BLOCKED.

~~~bash
bash tests/standalone_qa/php-image.sh /offline/php/usr /offline/app/vendor
bash tests/standalone_qa/ui-image.sh /offline/vue/node_modules
~~~

- PHP 7.4 Debian (gồm thư viện phụ thuộc), vendor chỉ chứa dependency Laravel 7 và PHPUnit 9.
  FUNC-ONLY, when `phpunit`, given `tests/ProbeTest.php::testRead`, then `PASS`.
  Phải ghi file test đã review vào inputs và regression_files và ánh xạ mỗi file tới AC.
  Mỗi file chạy toàn bộ một lần, PHPUnit không nạp cấu hình project, không data provider,
  yêu cầu JUnit đúng file/method, assertion dương, stdout, exit và không skip. Bootstrap
  Illuminate Database/Eloquent SQLite :memory: với namespace App và Tests. Đây là test
  thành phần, chưa bootstrap toàn bộ ứng dụng, queue, HTTP, migration hoặc MySQL/PostgreSQL.
  Chỉ dùng test và mã đã tin cậy. JUnit do PHPUnit sinh trong tiến trình chạy code,
  không cung cấp chứng thực độc lập chống mã cố ý giả mạo.
- Vue 3.5.13, compiler-sfc và esbuild 0.25.5 trong thư mục dependency riêng, thêm Chromium
  và playwright-core như image UI cũ. UI-CHANGE, when `vue`, given là chuỗi JSON
  `{"component":"Counter.vue","click":["inc","inc"],"observe":"out"}`, then `2/2`.
  SFC dùng input được duyệt. Không tự cài plugin, Mix, router hoặc store.
  Playwright click data-testid rồi đọc text và chụp cả hai viewport. Không chạy suite JS
  có sẵn bằng adapter này. Thiếu regression bắt buộc hay phụ thuộc ngoài fixture thì dừng.
  Không suy ra browser test đã bao phủ API. Xem fixture chạy thật trong tests/test_factory_large.py.

### Ví dụ ba phase

1. `devagent start guided "Sửa phép cộng"`, `devagent impact calc.py`, `devagent status ID`.
   Đọc quy tắc, luồng lạ, caller, hợp đồng, regression. impact phân tích tĩnh có giới hạn,
   gồm PHP use App và alias @/ phổ biến. Cần tự kiểm cạnh động, route, DB, job và API.
   Gửi JSON qua stdin của `devagent submit ID`. Xem [giao thức](skills/dev/references/standalone.md)
   và [mẫu plan + case](skills/dev/references/isolation.md). Gửi context kể cả khi không có câu hỏi. Gate 1 đối chiếu trích dẫn và chặn frontier mở. Gate 2
   khóa intent, quyết định, AC, vùng, danh sách input và image. Người dùng kiểm tra source,
   tính đầy đủ và đúng ngữ nghĩa, rồi tự chạy `devagent approve ID VERSION` và nhập cụm xác nhận.
   Quick cũng qua cả hai cổng. Không nhận run --background hay sandbox kiểu cũ.
2. Claim đúng task, nộp nội dung file và TC từng AC qua submit. Không tự format, sửa legacy
   hoặc tự ý đổi kiến trúc. `devagent dashboard ID` hiển thị đường dẫn báo cáo và version.
   Trạng thái trong SQLite, bản xuất dưới ~/.devagent/reports. Có thể duyệt nhiều vùng riêng trong cùng file.
   Không hỗ trợ tự xóa, đổi tên, đổi mode hay liên kết. Payload mỗi suite tối đa 20.000 file và 64 MiB,
   bỏ qua đường dẫn ẩn, vendor, node_modules, venv và tên nhạy cảm theo hub/snapshot.py.
   Kiểm danh sách inputs để không chuyển bí mật vào Docker. Không dùng hash để suy ra đúng nghiệp vụ.
3. Chạy `devagent qa ID VERSION`. Đọc QA_REPORT.md, stdout.log, thay đổi và ảnh nếu có.
   Khi lỗi, dừng. Chỉ người dùng chạy `devagent repair ID VERSION TASK` để quay lại code,
   giữ nguyên TC và chạy lại tất cả. Khi có bằng chứng, `devagent review ID VERSION TASK accept`
   hoặc reject duyệt toàn bộ candidate từ terminal, kèm bằng chứng audit và lý do N/A.
   Nhập review kèm receipt của lần QA, không dùng candidate. Đây là xác nhận local, không chứng thực danh tính độc lập. Nếu chính sách cần người duyệt
   riêng mà chưa có, dừng. Review không tự ghi file hay stage.

Sau duyệt, tùy chọn thủ công `devagent local apply ID VERSION` kiểm baseline rồi áp dụng
file text đủ điều kiện. `devagent local stage ID VERSION` tách riêng và từ chối khi đường dẫn
đích đã có thay đổi staged hoặc nội dung cũ lệch index. Dừng các editor tự ghi trong lúc áp dụng.
Không hỗ trợ worktree liên kết, filter ngoài, tên đặc biệt hoặc mode lạ cho đường này.
Nếu bị chặn, giữ nguyên việc đang làm, soát proposal.json và changes.txt thủ công.
Khi gián đoạn, đối chiếu ID, version, hash và lịch sử. Nếu lease mất, người dùng xác nhận
`devagent release ID VERSION TASK`. Khi xung đột mới xuất hiện dùng reopen kèm bằng chứng.
Không tự gửi lại khi chưa rõ kết quả. Không ghi nhận QA dang dở là thành công.

### Docker QA và bằng chứng

Cần Docker Linux local qua /var/run/docker.sock, image ID sha256 đã rà soát, không pull,
không mount host, không mạng ngoài, hạ quyền trước khi đọc source trong adapter.
Chỉ dùng image tin cậy không chứa thông tin đăng nhập, Git hoặc công cụ publish, không
volume, env hay healthcheck. Nhãn và digest dùng nhận diện, không chứng nhận an toàn.
Không nạp mã không tin cậy vào cùng interpreter với checker có đặc quyền. Nếu chưa có
adapter phù hợp, báo BLOCKED. Không dùng shell test tùy ý hoặc lệnh do worker đề xuất.

- FUNC-ONLY dùng nhãn devagent.qa=1, Python 3 tại /usr/bin/python3, libseccomp và /qa.py.
  Controller gọi observe(case) trong tiến trình con bị khóa exec và fork. Controller thu actual, đối chiếu ở host. Dựng lại image cũ trước khi chạy. UI-CHANGE dùng devagent.qa=playwright với
  /usr/bin/node, /ui.js và trình duyệt nội bộ. Driver duyệt trước có thể tạo tiến trình
  trình duyệt. Không dùng image UI để chạy shell, plugin hoặc build script từ project.
- /work/src chỉ gồm input đã duyệt. /work/request.json ghi nonce, candidate, suite và case.
  Trả đúng một JSON stdout, echo ba định danh, results cho từng ID kèm actual dạng chuỗi,
  status, assertions dương, attempts=1 và log. Cần leftovers=0 và cleanup_log có căn cứ.
  UI thêm screens theo từng case với JPEG base64 1440x900 và 390x844, mỗi ảnh ≤150.000 byte.
  Không chấp nhận skip, retry ngầm, lệch hash, stdout rỗng hoặc thiếu case.
- Ví dụ offline kiểm phép cộng, tồn kho tuần tự và tiêu đề HTML tĩnh, không thay suite thật.
  Trên Debian amd64 đủ thành phần cục bộ, chạy từ DevMemory:

~~~bash
export DEVAGENT_QA_IMAGE=$(bash tests/standalone_qa/image.sh)
export DEVAGENT_UI_IMAGE=$(bash tests/standalone_qa/ui-image.sh)
python -m pytest -q tests/test_standalone.py tests/test_standalone_tools.py
~~~

## Model Hub và Jev

Ưu tiên `devagent settings` trong dự án đích. Nếu muốn dùng lại giao diện web cũ, chỉ khi đó mới chạy lệnh sau.

```sh
~/.devagent/bin/devagent hub ui
```

Mở URL riêng được in trong terminal. UI chỉ lắng nghe trên 127.0.0.1 với cổng ngẫu nhiên. Không gửi URL chứa token cho người khác. Dùng Ctrl+C sau khi cấu hình xong. Các worker không cần UI hoặc DevMemory Server chạy nền. Nếu IDE và terminal ở hai máy hoặc container khác nhau, chúng phải dùng cùng HOME và đường dẫn project để thấy cùng cấu hình.

### Thiết lập

1. Trong **Thêm provider**, tạo từng model. Chọn mẫu FPT AI Factory, OpenCode Zen, OpenRouter, Ollama, OpenAI hoặc nhập Base URL hỗ trợ OpenAI Chat Completions. Ví dụ FPT dùng `https://token-api.fpt.ai/v1` và ID `Qwen4-35B-A3B`. Xác minh lại ID, quyền gọi API từ bên ngoài, đơn giá và quota trên tài khoản của bạn. Dùng **Tìm model** sau khi lưu nếu provider hỗ trợ GET /models. **Test** gọi API thật với dữ liệu mẫu và kiểm tra kết quả chat/JSON.
2. Dùng khóa trong kho khóa hệ điều hành hoặc nhập tên biến môi trường như `DEVAGENT_FPT_KEY`. Nếu không có keyring được hỗ trợ, dùng biến môi trường được cấp cho cả IDE và terminal. Không dán khóa vào chat. Dữ liệu SQLite ở `~/.devagent/data/hub.db` chỉ giữ tham chiếu khóa, cấu hình và thống kê. Xóa model trong UI để xóa khóa khỏi kho. Gỡ Standalone giữ nguyên dữ liệu.
3. Nếu muốn AI chọn model code, thêm mẫu **TypeSafe Jev** với `jev-latest` và khóa TypeSafe. Mẫu mặc định đọc `TYPESAFE_API_KEY`. Jev sử dụng [API System One Choice](https://docs.typesafe.ai/introduction/quickstart) riêng. Chỉ khai miễn phí khi đã xác minh cả giới hạn và việc tự chuyển sang tính phí.
4. Mở **Phân công agent**. Bật Hybrid, chọn Jev nếu cần và gán model theo bảng dưới. Đặt ngân sách dự án theo USD/ngày UTC. Mức 0 chặn cả Test và worker trả phí, bao gồm Jev nếu có phí. Lưu phân công. Model dùng chung trên máy, quyền gửi dữ liệu chỉ áp dụng cho dự án đang mở. Sửa thông số model sẽ bỏ gán model ở các dự án liên quan.
5. Kiểm tra `~/.devagent/bin/devagent hub config`. Mở chat mới và thử `/dev guided Thêm kiểm tra trường email và test hồi quy`. Theo dõi bằng `~/.devagent/bin/devagent dashboard --watch`. Mục **Lịch sử API** có 100 lần gọi gần nhất của dự án, gồm quyết định và độ tin cậy của Jev. Lệnh `usage ID` tách riêng `model_api` và token JSON của workflow.

| Vai trò | Cách gán |
|---|---|
| Developer, Backend, Frontend | Chọn model miễn phí cho code dễ và model mạnh cho code khó. Gán cùng model cho cả hai cột nếu muốn cố định |
| Explorer, Analyst, Architect, Planner, Splitter | Mỗi vai trò chỉ dùng một model. Jev không tham gia |
| Test_writer, Tester, Reviewer, Verifier, Documentation | Mỗi vai trò chỉ dùng một model. QA Docker thực thi test và kiểm tra bằng chứng |
| Điều phối và các ô Native IDE | IDE xử lý trực tiếp |

### Cách chọn model code

- CLI chỉ gọi Jev khi Hybrid được bật, có hai model code khác nhau, đã nhận task với lease hợp lệ và không chỉ định thủ công. Jev nhận mục tiêu, tiêu chí, số đường dẫn, rủi ro và dấu hiệu phụ thuộc. Jev không nhận brief chứa code hay danh sách tên file. Giữ mục tiêu và tiêu chí không chứa bí mật.
- Jev trả về easy hoặc hard. Khi độ tin cậy dưới 70%, không có Jev hoặc API quyết định lỗi, CLI dùng quy tắc cục bộ. Nhiều đường dẫn, quan hệ phụ thuộc hai chiều trong kế hoạch, hơn ba tiêu chí, yêu cầu review độc lập, rủi ro cao hoặc sửa lại được coi là khó. Jev không hạ mức với task rủi ro hoặc sửa lại. Đây là ước lượng từ kế hoạch và thông tin đầu vào, kiểm thêm liên kết import khi lập plan.
- Khi code dễ, ưu tiên model đã đánh dấu miễn phí. Chỉ chuyển sang lựa chọn dự phòng khi chạm giới hạn RPM, HTTP 429 hoặc đang chờ quota. Vai trò cố định dừng nếu lỗi. Nếu không muốn dùng model trả phí, để ngân sách bằng 0 hoặc yêu cầu `/dev --free-only`. Tùy chọn này bỏ qua Jev. Tiền dự phòng tính từ độ dài yêu cầu, giới hạn đầu ra và đơn giá nhập tay, sau đó đối soát theo usage nếu có. Hạn mức cục bộ không bảo đảm trần hóa đơn của nhà cung cấp.
- `hub route developer --run ID --task T1` xem trước mà không gọi mạng. Nếu có `jev_pending`, quyết định thực hiện khi chạy `hub work`. V3.2 khóa routing tự động, không cho ghi đè model hoặc difficulty. CLI chỉ chấp nhận model đã gán cho vai trò. Xem [giao thức cho IDE](skills/dev/references/model-hub.md).
- Lệnh hub work chỉ gửi brief được cung cấp và thông tin task cần thiết. Kết quả là đề xuất, không tự chạy lệnh hoặc ghi file. IDE nộp đề xuất, QA chạy riêng. Phải có quyền chia sẻ rõ ràng qua devagent share ID VERSION ở Phase 1 và offload=true trong plan cho phase sau. Bộ lọc bí mật không nhận diện mọi loại dữ liệu. Chỉ bật Hybrid khi chính sách dự án cho phép chia sẻ với các provider đã chọn. Native là mặc định.

## Cài đặt qua DevMemory Server và MCP

1. Chạy DevMemory từ cùng phiên bản mã. Nếu dùng Docker Compose, xây lại image bằng `docker compose up -d --build`. Giữ volume dữ liệu hiện có. Sao lưu trước khi nâng cấp.
2. Kết nối MCP theo [README](README.md). Cấp quyền ghi trên dự án cho tài khoản tạo phiên, kể cả khi chỉ khảo sát vì hệ thống vẫn lưu tiến độ. Không cần API key model riêng cho server.
3. Từ thư mục DevMemory, chạy các lệnh bên dưới. Bỏ `--agent codex` để cài cả Claude Code và Antigravity. Trình cài giữ nguyên các file người dùng đã sửa và báo xung đột. Khởi động lại IDE sau khi cài.

```sh
python scripts/ai_hub.py install --agent codex
python scripts/ai_hub.py status --agent codex
```

4. Mở repo nghiệp vụ đã đăng ký. Kiểm tra MCP có workflow_start, workflow_status, workflow_submit. Dùng trigger văn bản `dev` ở đầu tin nhắn, hoặc chọn skill dev của IDE (ví dụ `$dev` trên Codex). Chỉ dùng `/dev` nếu host có hiển thị slash command. Không cần sửa repo nghiệp vụ để đăng ký skill.
5. Trong **Kho kiến thức**, chọn dự án rồi nhấn **DevAgent**. Chọn phiên để xem quyết định, nhiệm vụ, người thực hiện, bằng chứng, thời gian và số lần sửa. Chủ phiên dùng cùng tài khoản web để duyệt đúng phiên bản. Sau khi duyệt, quay lại IDE và gõ `dev resume <id>`. Làm mới trang để xem tiến độ mới.

## Ví dụ dành riêng cho Server/MCP

```text
dev discover Tôi muốn bổ sung nghiệp vụ hoàn tiền
dev plan Xuất kết quả tìm kiếm ra CSV
dev --guided Thêm bộ lọc trạng thái
dev fix Lỗi mất bộ lọc khi chuyển trang
dev review
dev status
dev history <id>
dev pause <id>
dev resume <id>
dev stop <id>
```

| Lệnh sau dev | Hành vi |
|---|---|
| Không chỉ định hoặc --auto | IDE phân loại yêu cầu, chọn luồng thích hợp |
| analyze, discover, plan | Dừng ở phân tích, đặc tả hoặc kế hoạch. Muốn triển khai kế hoạch đã đóng dùng dev implement kèm ID để xác nhận lại trong phiên mới |
| audit, review, verify | Chỉ kiểm tra. Verify cần kết quả chạy kiểm thử |
| quick | Một thay đổi nhỏ, bỏ vòng hỏi khi đã rõ. Chuyển sang luồng đầy đủ nếu phát hiện rủi ro |
| guided | Duyệt kế hoạch và duyệt chuyển nhiệm vụ trên web |
| fix, refactor | Tái hiện lỗi hoặc lập mốc hành vi trước khi thay đổi |
| status, history | Xem phiên hoặc 100 sự kiện gần nhất |
| pause, resume, stop | Tạm dừng, tiếp tục sau khi kiểm tra workspace, hoặc hủy vĩnh viễn phiên. Các lệnh này không tự hủy tiến trình hệ điều hành |

## Cơ chế kiểm soát

- [Cấu hình YAML](app/workflow/flows.yaml) nằm trong image. Đổi cấu hình cần khởi động lại server. Thứ tự bước được chụp khi tạo phiên. Giới hạn mặc định là hai Worker mỗi phiên, quyền nhận việc 30 phút, tối đa hai vòng sửa mỗi task.
- Mỗi lần ghi phải gửi đúng version. Trùng phiên bản thì đọc lại trạng thái trước khi thử tiếp. SQLite lưu trong data/workflow.db riêng với chỉ mục và checkpoint cá nhân cũ. Lưu cả file này khi sao lưu. Dữ liệu phiên là thông tin chia sẻ với người đọc dự án, không tự hết hạn. Không gửi prompt, mã nguồn, bí mật, log hay URL có thông tin đăng nhập.
- Kế hoạch rủi ro cao cần chủ phiên duyệt qua web và tài khoản có quyền ghi khác review. Khi làm một mình, phiên này sẽ chờ người duyệt độc lập. Phiên rủi ro thấp có thể dùng cùng tài khoản, cần nói rõ mức kiểm chứng thực tế. Thay đổi phạm vi dùng revise và chốt lại trước khi tiếp tục. Phiên bị blocked không tự thử lại. Điều tra nguyên nhân rồi lập lại kế hoạch hoặc tạo phiên kế tiếp.
- IDE đánh giá nghiệp vụ và mức rủi ro, thực thi lệnh, mở Subagent khi được phép, dừng Worker, ghép thay đổi và kiểm thử. Server kiểm tra dữ liệu khai báo, không truy cập máy lập trình viên, không tự chạy LLM và không chứng thực việc thực thi từ xa. Không mở rộng quyền của runtime. Không cấp quyền tự commit, push hoặc triển khai.
- File claim là kiểm tra logic theo đường dẫn cùng dự án. Dùng đường dẫn tương đối từ repo gốc, không glob. Nên tách Worktree sạch cho từng Worker. Nếu không thể tách hoặc runtime không hỗ trợ, chạy tuần tự. Không tiếp tục sửa sau khi lease hết hạn. Dùng sandbox nếu cần giới hạn ghi ở mức hệ điều hành.
- So khớp bằng chứng với phiên bản được review. Nhiều task cần dấu vân tay từng file và chạy kiểm tra tích hợp trên cùng base. Các file bị Git bỏ qua, submodule và symlink cần đánh giá riêng. Không coi test bị skip là đạt. Số token và chi phí phụ thuộc runtime, chưa được thu cho từng workflow.

## CLI tùy chọn

Helper yêu cầu Python 3.11+ và Git. Chạy từ repo đang làm việc. Dùng đường dẫn tới bản cài skill tương ứng.

```sh
D="$HOME/.agents/skills/dev"
python "$D/devagent.py" doctor
python "$D/devagent.py" snapshot --base HEAD
python "$D/devagent.py" check --scope app --scope tests -- python -m pytest -q
```

`worktree` tạo checkout detached từ HEAD sạch ở thư mục tạm và trả đường dẫn. Kiểm tra thay đổi và tích hợp thủ công trước khi dọn. `check` chạy lệnh do bạn lựa chọn, trả JSON và exit code, phát hiện thay đổi ngoài phạm vi trước và sau khi chạy. Không dùng lệnh từ dữ liệu chưa tin cậy.

Client workflow.py đọc DEVMEMORY_MCP_TOKEN từ môi trường và DEVMEMORY_MCP_URL (mặc định http://127.0.0.1:8765/mcp, ngoài loopback cần HTTPS). Chỉ cấu hình trong phiên terminal tin cậy. Không đưa token vào câu lệnh hay môi trường chạy test của repo khác.

```sh
echo '{"title":"Review export","mode":"audit"}' | python "$D/workflow.py" start demo
python "$D/workflow.py" status demo
python "$D/workflow.py" history demo RUN_ID
echo '{"version":1,"action":"pause","summary":"Pause for handoff"}' | python "$D/workflow.py" submit demo RUN_ID
```

[Chi tiết giao thức](skills/dev/references/protocol.md) · [Quyền và vai trò](skills/dev/references/roles.md) · [Kiểm thử](tests/test_workflow.py)

## Theo dõi token từng bước

Gõ `dev usage <id>`, mở phiên trên trang DevAgent hoặc chạy `python "$D/workflow.py" usage demo RUN_ID`. MCP cung cấp `workflow_usage(project,run)`. Dữ liệu mới được ghi vào bảng workflow_usage trong workflow.db hiện có, không cần xóa DB. Phiên cũ không có số liệu hồi tố.

Bảng cộng token của đối số chuẩn hóa (gồm giá trị mặc định) và kết quả JSON gọn cho từng bước và loại thao tác thành công của workflow_start, workflow_submit và workflow_status có ID. Dùng bộ mã hóa cl100k_base ngoại tuyến. Không lưu bản sao nội dung trao đổi cho việc đo. Không tính JSON-RPC, lượt lỗi, tra cứu chi phí, web, công cụ memory, suy luận model, lịch sử chat, token cache hay lượt của Subagent ngoài MCP. Đây là ước lượng dung lượng trao đổi, không thể dùng để suy ra hóa đơn.

Dùng `--compact` với CLI hoặc `compact=true` với MCP để chỉ nhận bước kế, phiên bản và task đủ điều kiện. Mã lease chỉ xuất hiện lúc claim. Giữ trong phiên của Worker, không ghi vào log chung. Gọi release kèm lease và nội dung bàn giao trước khi đổi Worker. Khi mất mã, chờ hết hạn hoặc nhờ chủ phiên tạm dừng rồi mở lại sau khi kiểm tra workspace.

Khi gọi trực tiếp pytest hoặc python -m pytest qua helper check, công cụ kiểm báo cáo JUnit XML tạm. Nếu có ca bị bỏ qua, helper trả skipped và mã thoát khác 0 dù pytest trả 0. Với runner khác cần đọc kết quả trực tiếp. Bằng chứng được nộp qua MCP vẫn do client cung cấp.

## Kiểm thử Codex CLI thật trên DevMemory

Dùng Python 3.11+, Git, Codex CLI đã xác thực và môi trường Python có requirements cùng pytest. Để trống cổng loopback 8765. Lệnh dưới dùng quota model, tạo worktree detached từ HEAD và giữ lại worktree để xem diff. Chỉ chạy trên máy tin cậy. CLI cần hỗ trợ multi_agent_v2, xuất JSON và ghi rollout cục bộ.

```sh
python scripts/live_devagent.py --live
```

Kịch bản khởi động server thử với DB riêng, yêu cầu Codex dùng skill dev để thêm một regression test, gọi Explorer và Reviewer riêng, chạy test và nộp kết quả. Chỉ chấp nhận phiên completed với ít nhất hai ID con có sự kiện hoàn tất, usage khả dụng và đúng phạm vi Git. Hai thread khác nhau dùng chung tài khoản không thay thế phê duyệt của hai người. Phiên bản CLI khác cấu trúc log có thể chưa được nhận diện. Không chạy lệnh này trong bộ pytest mặc định.

Có thể đọc riêng các tệp rollout JSONL **của chính phiên vừa chạy**, chỉ định phiên gốc trước, sau đó các phiên con. Không chia sẻ tệp log thô vì có thể chứa dữ liệu nhạy cảm.

```sh
python skills/dev/codex_usage.py RUN_ID ROOT.jsonl EXPLORER.jsonl REVIEWER.jsonl
```

Bộ đọc lấy chênh lệch total_token_usage tích lũy. Cột total là toàn thread, gồm cả khởi động và trao đổi sau cùng. Dùng thread mới dành riêng cho mỗi lần kiểm thử. Không cộng thêm cached_input_tokens vào input_tokens hoặc reasoning_output_tokens vào output_tokens. Không cộng mặc định tổng của các thread vì phạm vi tổng hợp phụ thuộc CLI. by_observed_phase gán chênh lệch cho bước quan sát qua phản hồi MCP, không phải hóa đơn từng bước. Nhiều mốc chuyển bước trong cùng khoảng được ghi ambiguous. Thread con thiếu mốc riêng được ghi unattributed. Khi không có dữ liệu usage, công cụ báo lỗi thay vì lấy số token JSON thay thế.

### Chẩn đoán phiên kết thúc sớm

Chạy trên máy đã thực hiện bài thử, dùng đúng hai ID trong kết quả trước. Lệnh chỉ đọc rollout cục bộ trong CODEX_HOME/sessions, không khởi động server, không dùng quota và không xuất nội dung hội thoại.

```sh
python scripts/live_devagent.py --diagnose THREAD_ID RUN_ID
```

last_observed_step là mốc cuối đọc được từ phản hồi MCP, không chứng minh bước ấy đã hoàn thành. last_message_topic_hint chỉ là gợi ý chủ đề theo từ khóa. Khi thiếu mốc, số liệu ở unattributed thuộc cả thread và không thể tách theo bước. Nếu đã xóa rollout, không thể khôi phục từ worktree. Lần chạy live mới sẽ in thêm bước, phiên bản, số task và thứ tự thao tác từ DB trước khi dọn dữ liệu tạm.
