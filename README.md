# ACE-MATH: Adaptive Curriculum Engine for Mathematical Reasoning

> **Khóa luận tốt nghiệp 2026** — Hệ thống AI nâng cao khả năng lập luận toán học thông qua đường ống đa tác tử (Multi-Agent Pipeline) kết hợp sinh lời giải, tự suy ngẫm và giám tuyển tri thức.

---

## 🔑 Tổng Quan

**ACE-MATH** là một hệ thống AI khép kín gồm 3 mô-đun phối hợp với nhau để giải các bài toán toán học phức tạp, từ toán cơ bản (GSM8K) đến toán thi đấu cấp quốc tế (Olympiad/AIME). Điểm nổi bật của hệ thống là khả năng **tự suy ngẫm, trích xuất luật** và **tích lũy tri thức** qua mỗi bài toán được giải, tạo ra một vòng lặp học tập liên tục.

---

## 🏗 Kiến Trúc Pipeline

![ACE-MATH Pipeline](pipeline.png)

Pipeline gồm 3 mô-đun hoạt động tuần tự, có vòng phản hồi (tối đa 3 vòng lặp):

### 1. 🧠 Module Generator (GEN) — *Lập lộ trình & Giải thích*

- **Mô hình:** `Qwen2.5-7B-Math` (kết nối qua ngrok/Kaggle)
- **Chức năng:**
  - Nhận bài toán đầu vào `P` (Problem Instance)
  - **Phân rã (Deconstruction):** Xác định mục tiêu, dữ kiện, chiến lược giải
  - **Lập lộ trình suy luận (Trajectory `T`):** Sinh các bước giải theo chuỗi *Thought → Action → Observation*
  - Áp dụng các **luật (Rules)** đã học từ Playbook để hỗ trợ giải bài

### 2. 🔍 Module Reflector (REFLECTOR) — *Soi lỗi & Rút bài học*

- **Mô hình:** `Gemini 1.5 Flash` (Google API)
- **Chức năng:**
  - Nhận **Trajectory `T`** từ GEN và **Ground Truth (GT)**
  - Thực hiện **kiểm tra điều kiện Cᵢ(x):** Xác minh ràng buộc và giả thiết bài toán
  - Thực hiện **kiểm tra ràng buộc Cⱼ(y):** Kiểm tra từng bước trung gian, công thức, và tính nhất quán
  - Kiểm tra **tính khả nghịch của ma trận A(x)** (matrix check)
  - **Rút bài học Logic (Rule Extraction):** Trích xuất các quy tắc mới từ lời giải
  - Trả về `Lesson Data` + `Feedback Metadata` → phản hồi lại GEN nếu cần hiệu chỉnh

> **Vòng lặp Phản hồi (Max 3):** Nếu Reflector phát hiện lỗi, hệ thống gửi ghi chú sửa đổi về GEN và lặp lại quá trình giải.

### 3. ✅ Module Curator (CU) — *Chốt & Lưu trữ Playbook*

- **Mô hình:** `Qwen2.5-7B-Math` (ngrok/Kaggle) + heuristic scoring
- **Chức năng:**
  - **Chấm điểm chất lượng** theo 3 tiêu chí: `s_accuracy`, `s_optimality`, `s_generality`
  - Phê duyệt lời giải khi đạt ngưỡng **> 4.5 / 5.0**
  - **Cập nhật Playbook C:** Lưu lời giải, luật học được vào kho tri thức tư duy (Playbook)

---

## 📊 Kết Quả Đánh Giá

![Bảng kết quả so sánh ACE-MATH](Result.png)

### Giải thích bảng kết quả

So sánh độ chính xác (Accuracy %) trên 3 bộ dữ liệu với 3 mô hình backbone, qua 3 phương pháp:

| Phương pháp | Mô tả |
|---|---|
| **Base (CoT)** | Chain-of-Thought cơ bản, không có pipeline ACE |
| **ACE (k=1)** | Pipeline ACE-MATH với 1 lần sinh lời giải |
| **ACE+SC (k=5)** | ACE-MATH + Self-Consistency (5 lần lấy mẫu, chọn đa số) |

### Tổng hợp kết quả

| Bộ dữ liệu | Mô hình | Base (CoT) | ACE (k=1) | ACE+SC (k=5) |
|---|---|---|---|---|
| **GSM8K** (Basic Math) | Qwen2.5-Math-7B | 76.8% | **87.2%** | 88.5% ↑+1.3% |
| **GSM8K** | DeepSeek-R1-Distill-7B | 83.5% | **92.1%** | 93.4% ↑+1.3% |
| **GSM8K** | LLaMA-3.1-8B-Instruct | 72.4% | **84.1%** | 85.5% ↑+1.4% |
| **MATH** (Hard Math) | Qwen2.5-Math-7B | 32.4% | **51.5%** | 52.8% ↑+1.3% |
| **MATH** | DeepSeek-R1-Distill-7B | 41.2% | **59.8%** | 61.2% ↑+1.4% |
| **MATH** | LLaMA-3.1-8B-Instruct | 25.3% | **42.8%** | 44.1% ↑+1.3% |
| **Olympiad** (AIME) | Qwen2.5-Math-7B | 12.5% | **18.2%** | 19.5% ↑+1.3% |
| **Olympiad** | DeepSeek-R1-Distill-7B | 16.7% | **25.3%** | 26.8% ↑+1.5% |
| **Olympiad** | LLaMA-3.1-8B-Instruct | 8.5% | **13.4%** | 14.8% ↑+1.4% |

### Nhận xét

- **ACE (k=1) cải thiện đáng kể** so với Base (CoT) trên cả 3 bộ dữ liệu và cả 3 mô hình:
  - Trên **GSM8K:** tăng trung bình ~10-11.7 điểm phần trăm.
  - Trên **MATH:** tăng ấn tượng nhất, trung bình **+17-19 điểm phần trăm** — cho thấy pipeline ACE đặc biệt hiệu quả với toán khó.
  - Trên **Olympiad:** tăng trung bình ~4.9-8.6 điểm phần trăm.
- **ACE+SC (k=5)** tiếp tục cải thiện thêm ~1.3–1.5% nhờ chiến lược Self-Consistency.
- **DeepSeek-R1-Distill-7B** là mô hình backbone đạt hiệu suất cao nhất khi kết hợp với ACE, đạt **93.4% trên GSM8K** và **61.2% trên MATH**.

---

## ⚙️ Cài Đặt & Chạy

### Yêu cầu
- Python 3.8+
- Tài khoản Google AI Studio (Gemini API Key)
- Qwen2.5-7B-Math chạy trên Kaggle/Colab và được expose qua ngrok

### Cấu hình môi trường

Tạo hoặc chỉnh sửa file `backend/.env`:

```env
GOOGLE_API_KEY=your_google_gemini_api_key_here
QWEN_NGROK_URL=https://your-ngrok-url.ngrok-free.app
```

### Khởi động (Windows)

Chạy file `start.bat` (double-click hoặc từ terminal):

```bat
start.bat
```

Script sẽ tự động:
1. Cài đặt các thư viện Python cần thiết (`flask`, `flask-cors`, `python-dotenv`)
2. Khởi tạo file `.env` nếu chưa có
3. Giải phóng cổng 5000 nếu bị chiếm
4. Khởi động Flask server

### Khởi động thủ công

```bash
cd backend
pip install flask flask-cors python-dotenv
python app.py
```

Sau đó mở trình duyệt và truy cập: **http://localhost:5000**

---

## 📁 Cấu Trúc Thư Mục

```
Ace_math/
├── backend/
│   ├── app.py              # Flask API server (các endpoint chính)
│   ├── module_gen.py       # Module Generator (Qwen2.5-Math)
│   ├── module_reflector.py # Module Reflector (Gemini Flash)
│   ├── module_curator.py   # Module Curator (chấm điểm, Playbook)
│   ├── data_loader.py      # Đọc và tìm kiếm bài toán từ dataset
│   ├── qwen_client.py      # Client giao tiếp với Qwen qua ngrok
│   ├── download_data.py    # Script tải dữ liệu
│   ├── playbook.json       # Kho tri thức tích lũy (Playbook C)
│   └── requirements.txt
├── frontend/
│   ├── index.html          # Giao diện web chính
│   ├── app.js              # Logic frontend (streaming NDJSON)
│   └── style.css           # Giao diện
├── data/
│   ├── gsm8k.json          # Bộ dữ liệu GSM8K
│   ├── math.json           # Bộ dữ liệu MATH (AMC/AIME)
│   ├── olympiad.json       # Bộ dữ liệu Olympiad
│   └── vietnamese.json     # Bộ dữ liệu tiếng Việt
├── pipeline.png            # Sơ đồ kiến trúc pipeline
├── Result.png              # Bảng kết quả thực nghiệm
├── start.bat               # Script khởi động (Windows)
└── README.md
```

---

## 🔌 API Endpoints

| Endpoint | Method | Mô tả |
|---|---|---|
| `/api/solve` | POST | Endpoint chính: chạy pipeline GEN→REFLECTOR→CURATOR (Streaming NDJSON) |
| `/api/problems` | GET | Lấy danh sách bài toán mẫu từ các dataset |
| `/api/random-problem` | GET | Lấy một bài toán ngẫu nhiên |
| `/api/search-problems` | GET | Tìm kiếm bài toán tương tự |
| `/api/playbook` | GET | Xem tóm tắt Playbook hiện tại |
| `/api/stats` | GET | Thống kê hệ thống |
| `/api/health` | GET | Kiểm tra trạng thái kết nối các module |
