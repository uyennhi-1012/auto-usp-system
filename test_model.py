import google.generativeai as genai
import os

# ĐIỀN API KEY CỦA BẠN VÀO ĐÂY
api_key = os.environ.get("GEMINI_API_KEY", "").strip()
if not api_key:
    raise RuntimeError("Set the GEMINI_API_KEY environment variable before running.")
genai.configure(api_key=api_key)

print("Danh sách các model hình ảnh/văn bản bạn được phép dùng:")
for m in genai.list_models():
    if 'generateContent' in m.supported_generation_methods:
        print(m.name)
        
