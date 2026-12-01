# Contract Advisor: hướng dẫn cho người dùng

Contract Advisor đọc hợp đồng của bạn và nói bằng lời thường: bạn sẽ thật sự trả bao nhiêu, hợp đồng có tự gia hạn không, hạn chót để báo hủy là ngày nào, và điều gì nên hỏi lại bên kia. Công cụ **không quyết định thay bạn** và **không phải tư vấn pháp lí hay tài chính**.

## Trước khi dùng, bạn cần biết

- **Kết quả thể hiện trên slide giới thiệu dự án được tạo bằng OpenRouter API (mô hình `google/gemini-2.5-flash`). Mọi phương pháp ghép API khác không được thể hiện.** Nếu bạn dùng nhà cung cấp hoặc mô hình khác, kết quả có thể khác.
- **Kết quả có thể sai.** AI có thể đọc nhầm hoặc bỏ sót điều khoản. Mỗi kết luận đều kèm câu gốc trong hợp đồng; hãy đối chiếu. Không thấy cảnh báo không có nghĩa là hợp đồng không có vấn đề.
- **Hợp đồng quan trọng hoặc nhiều tiền, hãy hỏi luật sư hoặc chuyên gia.** Báo cáo chỉ giúp bạn biết nên hỏi gì.
- **Hợp đồng của bạn được gửi tới nhà cung cấp AI mà bạn chọn** (Google hoặc OpenRouter), không chỉ nằm trên trang này. Xem mục "Chọn cách kết nối AI" bên dưới.
- Phần tính toán (tỉ lệ tăng phí, tổng tiền, hạn chót) chạy bằng code, không do AI tự tính. Phần AI đọc và giải thích hợp đồng thì chưa được đo độ chính xác trên hợp đồng thật.

## Bạn cần chuẩn bị

1. **Hợp đồng** dạng `.pdf` (có chữ chọn được) hoặc `.txt`, tối đa 20 MB. File PDF chụp ảnh/scan thì chưa đọc được.
2. **Một API key** của chính bạn. Key giống như "chìa khóa" để dùng AI, bạn tự lấy, tự chịu hạn mức/chi phí của key đó.

## Bước 1: Lấy API key

**Cách A: Google Gemini (có bản miễn phí)**
1. Mở <https://aistudio.google.com/apikey> và đăng nhập tài khoản Google.
2. Bấm tạo key, rồi sao chép.
3. Lưu ý: Google cho biết với bản **miễn phí**, nội dung bạn gửi có thể được dùng để cải thiện sản phẩm và có người đọc ([điều khoản](https://ai.google.dev/gemini-api/terms)). Vì vậy **chỉ dùng key miễn phí cho hợp đồng mẫu hoặc không nhạy cảm**. Hợp đồng thật nên dùng key của dự án có bật thanh toán. Hạn mức và việc dùng được miễn phí ở nước bạn do Google quy định, hãy kiểm tra trong trang đó.

**Cách B: OpenRouter**
1. Mở <https://openrouter.ai/keys>, đăng ký và tạo key (có thể cần nạp một ít tiền).
2. Nội dung bạn gửi được chuyển tới nhà cung cấp mô hình mà OpenRouter chọn; chính sách dữ liệu tùy từng nhà cung cấp, bạn nên tự đọc.

## Bước 2: Dùng trang

(Chọn ngôn ngữ **VI** hoặc **EN** bằng nút ở góc trên trước khi phân tích. Cả giao diện lẫn báo cáo sẽ dùng ngôn ngữ đó, dù hợp đồng viết bằng tiếng nào; các câu trích nguyên văn vẫn giữ ngôn ngữ gốc của hợp đồng. Đổi ngôn ngữ sau khi có báo cáo thì phải phân tích lại.)

1. Mở trang web và đăng nhập bằng tài khoản và mật khẩu do người vận hành cấp cho bạn. Nếu nhập sai nhiều lần, trang khóa tạm khoảng một phút.
2. Chọn **Google Gemini** hoặc **OpenRouter**, dán key vào ô **API key**, bấm **Kiểm tra key**. Thấy "key dùng được" là xong. (Có thể có lựa chọn "Ollama": bỏ qua, nó chỉ dành cho người tự chạy trên máy cá nhân.)
3. Kéo thả hợp đồng vào khung tải lên.
4. (Không bắt buộc) Nhập lạm phát giả định mỗi năm để so sánh tiền các năm.
5. Đợi khoảng một đến vài phút rồi đọc báo cáo.

## Đọc báo cáo

- **Chi phí thật:** mức tăng phí trung bình mỗi năm (CAGR) và tỉ suất chi phí thực (IRR), kèm cách hiểu bằng lời.
- **Hạn chót báo không gia hạn:** ngày cuối để báo hủy, và còn bao nhiêu ngày.
- **Tự gia hạn:** hợp đồng có tự kéo dài không và điều kiện thế nào.
- **Biểu đồ khoản phải trả:** tiền theo từng kì và mức tăng so với kì trước.
- **Câu gốc:** đoạn nguyên văn trong hợp đồng làm bằng chứng cho mỗi điểm.
- **Điểm nên hỏi chuyên gia:** những chỗ rủi ro hoặc mơ hồ.
- **Điểm có thể đề nghị bên kia:** gợi ý có kèm ví dụ câu chữ. Đây chỉ là gợi ý, bạn tự quyết định.

## Về key và quyền riêng tư

- Key của bạn chỉ dùng cho lần phân tích đó. Trang **không lưu key vào đĩa, không ghi log**.
- Ô **"Nhớ key trong tab này"** mặc định tắt. Nếu bật, key được giữ trong trình duyệt đến khi bạn đóng tab. **Đừng bật trên máy dùng chung.**
- Key vẫn đi qua máy chủ của trang để gọi AI. Chỉ dùng trang do người bạn tin vận hành. Nên tạo một key riêng cho công cụ này và xóa/đổi sau khi dùng xong.
- File hợp đồng được xử lí tạm thời rồi xóa ngay sau khi phân tích.

## Gặp sự cố?

- **"Key không hợp lệ" hoặc hết hạn mức:** kiểm tra lại key trên trang của nhà cung cấp, hoặc thử nhà cung cấp còn lại.
- **Báo cáo trống hoặc thiếu:** có thể file là PDF scan (ảnh). Hãy dùng bản có chữ chọn được.
- **Trang mở chậm lần đầu (khoảng một phút):** bình thường với trang chạy gói miễn phí, đợi một chút rồi tải lại.
- **Kết quả lạ hoặc có vẻ sai:** đối chiếu câu gốc; nếu vẫn nghi ngờ, hỏi chuyên gia.

## Chưa hỗ trợ

PDF dạng ảnh quét, lãi suất thả nổi, và ngôn ngữ khác ngoài Việt/Anh.
