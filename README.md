# Contract Advisor

Trợ lí đọc hợp đồng cho người không có chuyên môn pháp lý hay tài chính. Công cụ trích các điều khoản (kèm câu gốc làm bằng chứng), **tính các con số bằng code** (CAGR, IRR, tổng cam kết, hạn chót báo không gia hạn), rồi dùng AI để giải thích bằng lời thường và gợi ý điều có thể hỏi bên kia. Công cụ **không đưa ra quyết định thay bạn**.

## Khai báo quan trọng (đọc trước khi dùng)

1. **Kết quả thể hiện trên slide giới thiệu dự án được tạo bằng OpenRouter API (mô hình `google/gemini-2.5-flash`). Mọi phương pháp ghép API khác không được thể hiện trong các kết quả đó.** Dùng Gemini trực tiếp, hoặc mô hình khác, có thể cho kết quả khác về độ chính xác, định dạng và chi phí. Nhóm chưa kiểm chứng các cách ghép khác và không cam kết chúng hoạt động như bản trình bày.
2. **Không phải tư vấn pháp lý hay tài chính.** Báo cáo được tạo tự động từ văn bản bạn cung cấp, chỉ mang tính thông tin và không thể thay thế hoàn toàn tư vấn của chuyên gia có chuyên môn. Hợp đồng giá trị lớn, phức tạp hoặc đang tranh chấp cần được chuyên gia xem. Quyết định luôn là của bạn.
3. **Mức độ kiểm chứng còn hạn chế.** Phần tính toán đã được thử trên 3 hợp đồng mẫu tổng hợp. Độ chính xác của bước AI trích xuất trên hợp đồng thật **chưa được đo**. AI có thể đọc sai, bỏ sót hoặc hiểu nhầm điều khoản; hãy luôn đối chiếu với câu gốc hiển thị trong báo cáo.
4. **Quyền riêng tư là trách nhiệm của bạn khi chọn nhà cung cấp AI.** Nội dung hợp đồng được gửi tới nhà cung cấp AI bạn chọn, không đi qua dịch vụ nào khác của nhóm.
   - **Gemini bản miễn phí:** theo [điều khoản của Google](https://ai.google.dev/gemini-api/terms) (đọc ngày 1/12/2026), với dịch vụ miễn phí Google dùng nội dung gửi lên và câu trả lời để cải thiện sản phẩm, và người duyệt có thể đọc. Chỉ dùng key miễn phí cho hợp đồng mẫu hoặc không nhạy cảm. Với bản có bật thanh toán, Google nêu là không dùng nội dung để cải thiện sản phẩm và chỉ ghi log có thời hạn để phát hiện vi phạm. Điều khoản có thể thay đổi; hãy tự kiểm tra bản mới nhất.
   - **OpenRouter:** nội dung được chuyển tới nhà cung cấp mô hình mà OpenRouter chọn; chính sách dữ liệu tùy từng nhà cung cấp. Hãy tự đọc chính sách trước khi gửi hợp đồng thật.
5. **Chi phí và hạn mức do key của bạn chịu.** Mỗi lần phân tích tiêu hao hạn mức hoặc tiền của tài khoản bạn tại nhà cung cấp. Nhóm không chịu trách nhiệm cho khoản phí hay việc hết hạn mức.

## Chế độ offline (Ollama, chạy hoàn toàn trên máy)

Chọn "Ollama" trên trang: không cần key, không cần mạng, hợp đồng không rời khỏi máy. Đây là lựa chọn phù hợp nhất cho hợp đồng nhạy cảm.

1. Cài [Ollama](https://ollama.com/download), rồi `ollama pull qwen2.5:7b`.
2. Đặt biến môi trường `OLLAMA_CONTEXT_LENGTH=16384` trước khi mở Ollama (mặc định ngắn, hợp đồng dài sẽ bị cắt).
3. Chạy `python webapp.py` **trên cùng máy** và chọn Ollama. Nếu trang chạy trên máy chủ khác, nó chỉ gọi được Ollama của máy chủ đó.

Giới hạn: GPU 4 GB VRAM chạy mô hình 7B sẽ tràn sang RAM nên chậm (có thể vài phút mỗi hợp đồng); chất lượng trích xuất thấp hơn Gemini; **chưa được thử với Ollama thật**. Kết quả trên slide không dùng chế độ này.

## Đưa lên mạng với tên miền cố định (miễn phí)

Tên miền cố định miễn phí = tên miền con của host, ví dụ `contract-advisor.onrender.com`. Tên không đổi giữa các lần chạy (khác `--share`).

1. Đưa `webapp.py`, `contract_advisor.py`, `requirements.txt`, `render.yaml` lên một repo GitHub.
2. Vào render.com, đăng nhập bằng GitHub, chọn **New → Blueprint**, chọn repo. Render đọc `render.yaml` và cấp địa chỉ `https://<tên>.onrender.com`.
3. Mặc định `WEBAPP_OPEN=1`: ai cũng mở được, mỗi người dùng key của mình. Muốn khóa bằng mật khẩu, xóa biến đó và đặt `WEBAPP_PASSWORD`.

Giới hạn của gói miễn phí: trang ngủ sau một thời gian không có người vào, lần mở đầu chậm khoảng một phút; không phải 24/24 thật. Chế độ Ollama không dùng được trên máy chủ. Tên miền riêng (ví dụ `.com`) phải mua và gắn thêm trong cài đặt của Render.

## Cách xử lý API key

- Mỗi người dùng nhập **key của chính mình** trên trang web. Không có key dùng chung.
- Key đi cùng yêu cầu phân tích của bạn tới máy chủ, được dùng cho đúng yêu cầu đó, rồi bỏ. Máy chủ **không lưu key vào đĩa, không ghi log và không đưa key vào thông báo lỗi**.
- Ô "Nhớ key trong tab này" (mặc định tắt) lưu key trong `sessionStorage` của trình duyệt, tự xóa khi đóng tab. Đừng bật trên máy dùng chung.
- Nếu bạn chạy trang qua `--share`, lưu lượng đi qua Cloudflare Tunnel. Người chạy máy chủ có thể xem được yêu cầu đến máy của họ, nên **chỉ nhập key vào máy chủ của người bạn tin**, hoặc tự chạy trang trên máy mình.
- Nên tạo key riêng cho công cụ này và xóa/đổi key sau khi dùng.

## Lấy API key

- **Google Gemini:** vào <https://aistudio.google.com/apikey>, đăng nhập Google và tạo key. Hạn mức và việc có dùng được miễn phí tại quốc gia của bạn do Google quy định; hãy kiểm tra trong Google AI Studio.
- **OpenRouter:** vào <https://openrouter.ai/keys>, tạo key (có thể cần nạp tiền để dùng một số mô hình).

Trang web chỉ chấp nhận ba nhà cung cấp: Gemini, OpenRouter và Ollama (cục bộ). Địa chỉ máy chủ AI không nhập tự do để tránh bị lợi dụng làm máy chủ gọi tới địa chỉ tùy ý.

## Cài đặt và chạy (Windows PowerShell)

```powershell
pip install flask openai pypdf pydantic python-dateutil
python webapp.py                  # đặt mật khẩu cho trang, rồi mở http://127.0.0.1:5000
python webapp.py --share          # tạo link https công khai (cần cloudflared)
python webapp.py --host 0.0.0.0   # chỉ cho thiết bị trong mạng nội bộ
```

Biến môi trường `WEBAPP_PASSWORD` có thể đặt sẵn mật khẩu trang. Trang chỉ tồn tại khi script đang chạy; Ctrl+C để tắt. Tệp tải lên được xử lý trong thư mục tạm và xóa ngay sau đó.

Bản dòng lệnh (`python contract_advisor.py`) vẫn dùng biến môi trường `OPENROUTER_API_KEY`. Tự kiểm tra phần tính toán và bộ lọc: `python contract_advisor.py --test`.

## Cách dùng trang web

1. Chọn nhà cung cấp, dán key, bấm **Kiểm tra key**.
2. Tải hợp đồng (`.pdf` có chữ chọn được, hoặc `.txt`, tối đa 20 MB). PDF scan dạng ảnh chưa đọc được.
3. (Tùy chọn) nhập lạm phát giả định mỗi năm.
4. Đọc báo cáo: chi phí thật, hạn chót báo không gia hạn, tự gia hạn, bảng khoản phải trả theo kỳ, câu gốc trong hợp đồng, điểm cần hỏi chuyên gia, điểm có thể đề nghị bên kia.

## Trạng thái kiểm thử và giới hạn đã biết

- Đã kiểm thử bằng bộ giả lập AI: đăng nhập, kiểm tra key, luồng phân tích, việc key không xuất hiện trong phản hồi hay thông báo lỗi, giao diện trên máy tính và điện thoại. **Chưa thử với key Gemini thật**; điểm cuối tương thích OpenAI của Gemini được dùng theo tài liệu của Google và cần được thử thật trước khi tin cậy.
- Chưa đọc PDF ảnh quét (chưa có OCR). Chưa tính lãi thả nổi (báo là chưa hỗ trợ).
- Bộ lọc chặn câu khuyên quyết định hiện được viết cho tiếng Anh. Nội dung do AI viết (giải thích, lời miễn trừ) đang bằng tiếng Anh; chọn ngôn ngữ báo cáo là việc chưa làm.
- Bước trích xuất có thể bỏ sót điều khoản; "không thấy cảnh báo" không có nghĩa là "không có vấn đề".
