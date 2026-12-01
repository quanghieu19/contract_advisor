# Contract Advisor

Trợ lí đọc hợp đồng cho người không có chuyên môn pháp lí hay tài chính. Công cụ trích các điều khoản kèm câu gốc làm bằng chứng, **tính các con số bằng code** (CAGR, IRR, tổng cam kết, hạn chót báo không gia hạn), rồi dùng AI giải thích bằng lời thường và gợi ý điều có thể hỏi bên kia. Công cụ **không quyết định thay bạn**.

## Khai báo quan trọng (đọc trước khi dùng)

1. **Kết quả thể hiện trên slide giới thiệu dự án được tạo bằng OpenRouter API (mô hình `google/gemini-2.5-flash`). Mọi phương pháp ghép API khác (Gemini trực tiếp, Ollama, mô hình khác) không được thể hiện trong các kết quả đó** và có thể cho độ chính xác, định dạng và chi phí khác. Nhóm chưa kiểm chứng các cách ghép khác.
2. **Không phải tư vấn pháp lí hay tài chính.** Báo cáo tạo tự động từ văn bản bạn cung cấp, chỉ mang tính thông tin, không thay thế chuyên gia. Hợp đồng giá trị lớn, phức tạp hoặc đang tranh chấp cần chuyên gia xem. Quyết định luôn là của bạn.
3. **Độ chính xác của bước AI chưa được đo trên hợp đồng thật.** Phần tính toán mới được thử trên 3 hợp đồng mẫu tổng hợp. AI có thể đọc sai, bỏ sót hoặc hiểu nhầm điều khoản; luôn đối chiếu với câu gốc trong báo cáo. "Không thấy cảnh báo" không có nghĩa là "không có vấn đề".
4. **Nội dung hợp đồng được gửi tới nhà cung cấp AI bạn chọn.** Quyền riêng tư phụ thuộc lựa chọn đó (xem bảng dưới). Chỉ chế độ Ollama giữ toàn bộ nội dung trên máy bạn.
5. **Chi phí và hạn mức do key của bạn chịu.** Nhóm không chịu trách nhiệm cho khoản phí hay việc hết hạn mức.

## Chọn nhà cung cấp AI

| Nhà cung cấp | Cần | Dữ liệu đi đâu | Ghi chú |
|---|---|---|---|
| **Google Gemini** | Key từ <https://aistudio.google.com/apikey> | Tới Google | Theo [điều khoản Google](https://ai.google.dev/gemini-api/terms) (đọc 1/12/2026): bản **miễn phí** Google dùng nội dung để cải thiện sản phẩm và người duyệt có thể đọc, nên chỉ dùng cho hợp đồng mẫu hoặc không nhạy cảm. Bản có bật thanh toán không dùng nội dung để cải thiện sản phẩm, chỉ ghi log có thời hạn để phát hiện vi phạm. Điều khoản có thể đổi; tự kiểm tra bản mới nhất. Hạn mức và việc dùng được miễn phí tại quốc gia của bạn do Google quy định. |
| **OpenRouter** | Key từ <https://openrouter.ai/keys> (có thể cần nạp tiền) | Tới OpenRouter, rồi tới nhà cung cấp mô hình được chọn | Chính sách dữ liệu tùy từng nhà cung cấp mô hình; tự đọc trước khi gửi hợp đồng thật. Đây là cách ghép dùng cho kết quả trên slide. |
| **Ollama (offline)** | Cài [Ollama](https://ollama.com/download), không cần key | Không rời máy bạn | Chỉ chạy khi trang web chạy trên **cùng máy** có Ollama. Xem mục riêng bên dưới. |

Trang web chỉ chấp nhận ba nhà cung cấp trên. Địa chỉ máy chủ AI không nhập tự do, để trang không bị lợi dụng gọi tới địa chỉ tùy ý.

## Cách xử lí API key

- Mỗi người dùng nhập **key của chính mình** trên trang. Không có key dùng chung.
- Key đi cùng yêu cầu phân tích tới máy chủ, dùng cho đúng yêu cầu đó rồi bỏ. Máy chủ **không lưu key vào đĩa, không ghi log, không đưa vào thông báo lỗi**.
- Ô "Nhớ key trong tab này" (mặc định tắt) lưu key trong `sessionStorage` của trình duyệt, tự xóa khi đóng tab. Đừng bật trên máy dùng chung.
- Khi dùng bản đã đưa lên mạng, key của bạn đi qua máy chủ của người vận hành trang. **Chỉ nhập key vào trang của người bạn tin**, hoặc tự chạy trang trên máy mình. Nên tạo key riêng cho công cụ này và xóa/đổi sau khi dùng.

## Chạy trên máy bạn

```powershell
pip install flask openai pypdf pydantic python-dateutil
python webapp.py                  # đặt mật khẩu, rồi mở http://127.0.0.1:5000
python webapp.py --share          # link https tạm thời qua Cloudflare Tunnel (cần cloudflared); đổi mỗi lần chạy
python webapp.py --host 0.0.0.0   # cho thiết bị trong mạng nội bộ
```

`WEBAPP_PASSWORD` đặt sẵn mật khẩu trang (một mật khẩu chung); `WEBAPP_USERS` cho nhiều tài khoản riêng. Ctrl+C để tắt. Tệp tải lên được xử lí trong thư mục tạm và xóa ngay sau đó.

Bản dòng lệnh `python contract_advisor.py` vẫn dùng biến môi trường `OPENROUTER_API_KEY`. Tự kiểm tra phần tính toán và bộ lọc: `python contract_advisor.py --test`.

### Chế độ offline với Ollama

1. Cài Ollama, chạy `ollama pull qwen2.5:7b`.
2. Đặt biến môi trường `OLLAMA_CONTEXT_LENGTH=16384` trước khi mở Ollama (mặc định ngắn, hợp đồng dài bị cắt).
3. Chạy `python webapp.py` trên cùng máy, chọn "Ollama" trên trang (ô key tự ẩn).

Giới hạn: GPU ít VRAM (ví dụ 4 GB) chạy mô hình 7B sẽ tràn sang RAM nên chậm, có thể vài phút mỗi hợp đồng; chất lượng trích xuất thấp hơn Gemini. **Chưa thử với Ollama thật.**

## Đưa lên mạng với tên miền cố định (miễn phí)

Tên miền miễn phí cố định là tên miền con của host, ví dụ `contract-advisor.onrender.com`; tên không đổi giữa các lần chạy (khác `--share`).

1. Đưa `webapp.py`, `contract_advisor.py`, `requirements.txt`, `render.yaml`, `README.md` lên một repo GitHub.
2. Trên render.com: đăng nhập bằng GitHub → **New → Blueprint** → chọn repo → **Apply**.
3. Trang được khóa bằng tài khoản. Trong Render (mục **Environment**) đặt `WEBAPP_USERS` dạng `ten1:matkhau1,ten2:matkhau2` (mật khẩu không chứa dấu phẩy). Muốn mở công khai không đăng nhập thì đặt `WEBAPP_OPEN=1` và bỏ `WEBAPP_USERS`.

Giới hạn: gói miễn phí tự ngủ khi lâu không có người vào, lần mở đầu chậm khoảng một phút (không phải 24/24 thật). Chế độ Ollama không dùng được trên máy chủ. Tên miền riêng (ví dụ `.com`) phải mua và gắn thêm trong cài đặt của Render. Chính sách và giới hạn hiện tại của Render chưa được kiểm tra; **chưa triển khai thử thực tế**.

Nếu mở công khai không đăng nhập, ai cũng có thể tải tệp lên máy chủ; tiền AI do key của từng người chịu, nhưng tài nguyên máy chủ do người vận hành chịu.

## Cách dùng

1. Chọn nhà cung cấp, dán key (trừ Ollama), bấm **Kiểm tra key**.
2. Tải hợp đồng (`.pdf` có chữ chọn được hoặc `.txt`, tối đa 20 MB). PDF scan dạng ảnh chưa đọc được.
3. (Tùy chọn) nhập lạm phát giả định mỗi năm.
4. Đọc báo cáo: chi phí thật, hạn chót báo không gia hạn, tự gia hạn, bảng khoản phải trả theo kì, câu gốc trong hợp đồng, điểm nên hỏi chuyên gia, điểm có thể đề nghị bên kia.

## Trạng thái kiểm thử và giới hạn đã biết

- Đã kiểm thử bằng AI giả lập: đăng nhập, kiểm tra key, luồng phân tích, việc key không xuất hiện trong phản hồi hay thông báo lỗi, giao diện máy tính và điện thoại. **Chưa thử với key Gemini hoặc OpenRouter thật, chưa thử Ollama thật, chưa thử triển khai Render thật.** Điểm cuối tương thích OpenAI của Gemini và Ollama chạy theo tài liệu của họ và cần thử thật trước khi tin cậy.
- Chưa đọc PDF ảnh quét (chưa có OCR). Chưa tính lãi thả nổi (báo là chưa hỗ trợ).
- Ngôn ngữ: giao diện và toàn bộ báo cáo dùng **một ngôn ngữ duy nhất**, Việt (VI) hoặc Anh (EN), chọn bằng nút ở góc trên, bất kể hợp đồng viết bằng tiếng nào. Câu trích nguyên văn làm bằng chứng vẫn giữ ngôn ngữ của hợp đồng. Phần báo cáo do AI dịch/viết nên có thể sai sót; bộ lọc chặn câu khuyên quyết định đã có cho cả hai ngôn ngữ nhưng **chưa thử với AI thật**. Ngôn ngữ khác ngoài VI/EN chưa hỗ trợ.
- Bước trích xuất có thể bỏ sót điều khoản.

## Tệp trong repo

- `webapp.py`: giao diện web và các route (`/`, `/login`, `/api/check`, `/analyze`).
- `contract_advisor.py`: trích xuất, tính toán, bộ lọc, lời miễn trừ; cũng chạy được bằng dòng lệnh.
- `requirements.txt`, `render.yaml`: cấu hình triển khai Render.
