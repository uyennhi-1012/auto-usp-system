import pandas as pd
import time
import json
import requests
import os
import re
import PIL.Image
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException
from datetime import datetime

# THƯ VIỆN AI MỚI NHẤT CỦA GOOGLE
from google import genai
from google.genai import types

# ================= CẤU HÌNH HỆ THỐNG =================
API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
if not API_KEY:
    raise RuntimeError("Set the GEMINI_API_KEY environment variable before running.")
client = genai.Client(api_key=API_KEY)

# ================= CÁC HÀM XỬ LÝ DỮ LIỆU & CÀO WEB =================

def get_product_data(driver, sku):
    try:
        wait = WebDriverWait(driver, 10)  
        
        print(f"[{sku}] Bước 1: Truy cập thẳng vào kết quả tìm kiếm...")
        search_url = f"https://rabity.vn/search?q={sku}"
        driver.get(search_url)

        time.sleep(3)

        print(f"[{sku}] Bước 2: Chuyển hướng vào trang chi tiết sản phẩm...")
        if "/products/" not in driver.current_url:
            try:
                first_product = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, ".box-info h4 a, .product-item a")))
                product_url = first_product.get_attribute("href")
                driver.get(product_url) 
            except TimeoutException:
                print(f" ⚠️ Không tìm thấy sản phẩm cho mã {sku}. Đang bỏ qua...")
                return None, None, None, None  

        print(f"[{sku}] Bước 3: Đang lấy tên sản phẩm...")
        name_element = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "h1"))) 
        product_name = name_element.text

        print(f"[{sku}] Bước 4: Đang tải hình ảnh sản phẩm...")
        img_elements = wait.until(EC.presence_of_all_elements_located((By.CSS_SELECTOR, "div.gallery-column.style-navigation-2 img, .swiper-wrapper img, .product-single__photo img")))

        img_paths = []
        for index, img_element in enumerate(img_elements[:3]):
            img_url = img_element.get_attribute("src")
            if not img_url or str(img_url).strip() == "":
                img_url = img_element.get_attribute("data-src")
            
            if not img_url or str(img_url).strip() == "" or str(img_url) == "None":
                continue

            img_url_str = str(img_url)
            if img_url_str.startswith("//"):
                img_url_str = "https:" + img_url_str

            img_path = f"images/{sku}_{index + 1}.jpg"
            try:
                response = requests.get(img_url_str)
                with open(img_path, 'wb') as f:
                    f.write(response.content)
                img_paths.append(img_path)
            except Exception as e:
                print(f" Lỗi nhỏ khi tải 1 ảnh phụ: {e}")

        if len(img_paths) == 0:
            print(f" ⚠️ Có tên nhưng không tìm thấy link ảnh cho mã {sku}.")
            return None, None, None, None  

        print(f"[{sku}] Bước 4.1: Đang lấy thông tin size/màu...")
        size_info = "Không có dữ liệu"
        color_info = "Không có dữ liệu"
        try:
            time.sleep(2) 
            
            color_elements = driver.find_elements(By.CSS_SELECTOR, ".tooltip-color")
            found_colors = set()
            for el in color_elements:
                color_text = el.get_attribute("textContent").replace('"', '').replace("'", "").strip()
                if color_text:
                    found_colors.add(color_text)
            
            if found_colors:
                color_info = f"{len(found_colors)} màu ({', '.join(found_colors)})"

            size_elements = driver.find_elements(By.CSS_SELECTOR, ".item-variant input")
            size_texts = [el.get_attribute("value") for el in size_elements if el.get_attribute("value")]
            
            if not size_texts:
                size_elements = driver.find_elements(By.CSS_SELECTOR, ".item-variant span")
                size_texts = [el.get_attribute("textContent") for el in size_elements]

            raw_size_text = " ".join(size_texts).lower()
            
            if raw_size_text:
                ages = [int(x) for x in re.findall(r'(\d+)\s*(?:y|t|tuổi)', raw_size_text, re.IGNORECASE)]
                weights = []
                for match in re.findall(r'(\d+)\s*-\s*(\d+)\s*kg', raw_size_text, re.IGNORECASE):
                    weights.extend([int(match[0]), int(match[1])])
                if not weights:
                    weights = [int(x) for x in re.findall(r'(\d+)\s*kg', raw_size_text, re.IGNORECASE)]
                
                shoe_sizes = []
                cms = []
                shoe_pairs = re.findall(r'(\d+)\s*-\s*(\d+(?:\.\d+)?)\s*cm', raw_size_text, re.IGNORECASE)
                
                if shoe_pairs:
                    shoe_sizes = [int(m[0]) for m in shoe_pairs]
                    cms = [float(m[1]) for m in shoe_pairs]
                else:
                    cms = [float(x) for x in re.findall(r'(\d+(?:\.\d+)?)\s*cm', raw_size_text, re.IGNORECASE)]
                    shoe_sizes = [int(x) for x in re.findall(r'\b(1[5-9]|[2-4]\d)\b(?!\s*(?:y|t|tuổi|kg|cm|\.))', raw_size_text)]
                
                if ages or weights: 
                    age_str = f"{min(ages)} - {max(ages)} tuổi" if ages else ""
                    weight_str = f"{min(weights)} - {max(weights)} kg" if weights else ""
                    
                    if age_str and weight_str:
                        size_info = f"{age_str} | cân nặng: {weight_str}"
                    elif age_str or weight_str:
                        size_info = f"{age_str}{weight_str}"
                        
                elif shoe_sizes or cms: 
                    shoe_str = f"Size: {min(shoe_sizes)} - {max(shoe_sizes)}" if shoe_sizes else ""
                    cm_str = ""
                    if cms:
                        min_cm = int(min(cms)) if min(cms).is_integer() else min(cms)
                        max_cm = int(max(cms)) if max(cms).is_integer() else max(cms)
                        cm_str = f"{min_cm} - {max_cm} cm"
                    
                    if shoe_str and cm_str:
                        size_info = f"{shoe_str} | {cm_str}"
                    elif shoe_str:
                        size_info = shoe_str
                    elif cm_str:
                        size_info = f"Size: {cm_str}"

        except Exception as e:
            pass

        print(f"[{sku}] ✔️ Lấy dữ liệu thành công!")
        return product_name, img_paths, size_info, color_info
    
    except Exception as e:
        print(f" ❌ Lỗi hệ thống khi xử lý mã {sku}: {e}")
        return None, None, None, None  

# ================= 2. HÀM GỌI API GEMINI =================
def generate_usp(product_name, img_paths):
    max_retries = 3 
    
    for attempt in range(max_retries):
        try:
            images = [PIL.Image.open(path) for path in img_paths]
            
            # ĐÃ SỬA: Kéo sát lề trái để tránh lỗi IndentationError
            prompt = f"""Bạn là Copywriter cho thương hiệu Rabity. Tone of voice: tập trung vào chất lượng, từ đó tạo ra điều gì tốt cho bé.
Dựa vào {len(images)} hình ảnh (bao gồm các góc độ/chi tiết) và tên sản phẩm "{product_name}", hãy viết 5 điểm nổi bật (USP) để thuyết phục khách hàng mua.

Bắt buộc trả về định dạng JSON chính xác theo cấu trúc sau:
{{
    "usp_1": "Nội dung USP 1...",
    "usp_2": "Nội dung USP 2...",
    "usp_3": "Nội dung USP 3...",
    "usp_4": "Nội dung USP 4...",
    "usp_5": "Nội dung USP 5..."
}}"""
            
            response = client.models.generate_content(
                model='gemini-3.5-flash-lite',  
                contents=[prompt] + images,     
                config=types.GenerateContentConfig(
                    response_mime_type="application/json", 
                )
            )
            return json.loads(response.text)
        
        except Exception as e:
            error_msg = str(e)
            print(f" ⚠️ Lỗi AI (Lần thử {attempt + 1}/{max_retries}): {error_msg}")
            
            if attempt < max_retries - 1:
                if "429" in error_msg or "RESOURCE_EXHAUSTED" in error_msg:
                    print("⏳ Chạm ngưỡng giới hạn API miễn phí. Đang đợi 60 giây để phục hồi...")
                    time.sleep(60)
                else:
                    print("⏳ Đợi 10 giây rồi thử lại...")
                    time.sleep(10)
            else:
                print("❌ Đã thử nhiều lần nhưng API vẫn từ chối. Đành bỏ qua phần AI.")
                return None

# ================= 3. LUỒNG CHẠY CHÍNH (MAIN PROCESS) =================
def main():
    print("Bắt đầu đọc file input.xlsx...")
    try:
        df = pd.read_excel('input.xlsx', dtype={'SKU': str})
        
        sku_list = []
        for item in df['SKU'].tolist():
            if pd.notna(item) and str(item).strip() != "":
                clean_sku = str(item).strip()
                if clean_sku.endswith(".0"):
                    clean_sku = clean_sku[:-2]
                sku_list.append(clean_sku)
                
    except FileNotFoundError:
        print("Lỗi: Không tìm thấy file input.xlsx.")
        return
    
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()))
    results = []

    for sku in sku_list:
        print(f"\n--- Đang xử lý: {sku} ---")
        
        name, img_paths, size_info, color_info = get_product_data(driver, sku)
        
        if name and img_paths:
            print(f"Đã trích xuất thành công thông tin cho: {name}")
            
            results.append({
                "Mã Sản Phẩm": sku,
                "Tên Sản Phẩm": name,
                "Phân Loại Màu": color_info,   
                "Kích Thước": size_info       
            })
            print(f"[{sku}] Đã lưu vào bộ nhớ tạm!")
        else:
            print(f"[{sku}] ⏭️ Bỏ qua mã này, tự động chuyển sang mã tiếp theo...")
        
        print("⏳ Đang nghỉ 5 giây trước khi sang sản phẩm tiếp theo...")
        time.sleep(5)

    driver.quit()

    if results:
        output_df = pd.DataFrame(results)
        timestamp = datetime.now().strftime("%H%M%S")
        file_name = f'output_thong_tin_san_pham_{timestamp}.xlsx'
        
        output_df.to_excel(file_name, index=False)
        print(f"\n🎉 XONG! Đã lưu kết quả gọn gàng vào file {file_name}")
    else:
        print("\nKhông có dữ liệu nào được xử lý thành công.")

if __name__ == "__main__":
    os.makedirs('images', exist_ok=True)
    main()
