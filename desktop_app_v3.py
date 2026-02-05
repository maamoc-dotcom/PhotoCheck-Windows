import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import threading
import os
import subprocess # สำหรับสั่งเปิดไฟล์ใน Mac
import platform
from sentence_transformers import SentenceTransformer, util
from PIL import Image, ImageTk

# --- ตั้งค่า ---
HF_OFFLINE = True 
if HF_OFFLINE:
    os.environ["HF_HUB_OFFLINE"] = "1"

class VisualDuplicateFinder:
    def __init__(self, root):
        self.root = root
        self.root.title("โปรแกรมตรวจรูปซ้ำ V3 - มีระบบพรีวิว (Visual Preview)")
        self.root.geometry("1000x750") # ขยายหน้าจอให้กว้างขึ้น

        # --- 1. ส่วนบน: ปุ่มควบคุม ---
        frame_top = tk.Frame(root, bg="#f0f0f0", pady=10)
        frame_top.pack(fill="x")

        self.btn_browse = tk.Button(frame_top, text="📂 1. เลือกโฟลเดอร์", command=self.browse_folder, height=2)
        self.btn_browse.pack(side="left", padx=20)

        self.btn_start = tk.Button(frame_top, text="🚀 2. เริ่มสแกน", command=self.start_thread, state=tk.DISABLED, bg="#4CAF50", height=2)
        self.btn_start.pack(side="left", padx=5)

        self.lbl_status = tk.Label(frame_top, text="กรุณาเลือกโฟลเดอร์...", fg="gray", bg="#f0f0f0")
        self.lbl_status.pack(side="left", padx=20)

        # --- 2. ส่วนกลาง: ตารางรายการ (Treeview) ---
        frame_list = tk.Frame(root)
        frame_list.pack(fill="both", expand=True, padx=10, pady=5)

        # สร้างตาราง
        columns = ("score", "file1", "file2")
        self.tree = ttk.Treeview(frame_list, columns=columns, show="headings", height=8)
        
        # ตั้งชื่อหัวตาราง
        self.tree.heading("score", text="ความเหมือน (%)")
        self.tree.heading("file1", text="รูปต้นฉบับ (A)")
        self.tree.heading("file2", text="รูปคู่กรณี (B)")
        
        # จัดขนาด
        self.tree.column("score", width=100, anchor="center")
        self.tree.column("file1", width=300)
        self.tree.column("file2", width=300)
        
        # Scrollbar
        scrollbar = ttk.Scrollbar(frame_list, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # ผูก event เมื่อคลิกเลือกรายการ
        self.tree.bind("<<TreeviewSelect>>", self.on_select_row)
        # ผูก event ดับเบิ้ลคลิกเพื่อเปิดไฟล์จริง
        self.tree.bind("<Double-1>", self.on_double_click)

        # --- 3. ส่วนล่าง: พื้นที่แสดงรูป (Preview) ---
        frame_preview = tk.LabelFrame(root, text="👁️ Preview (คลิกที่ตารางด้านบนเพื่อดูรูป)", height=300)
        frame_preview.pack(fill="both", expand=True, padx=10, pady=10)

        # แบ่งซ้ายขวา
        self.panel_left = tk.Frame(frame_preview, bg="white")
        self.panel_left.pack(side="left", fill="both", expand=True, padx=5, pady=5)
        
        self.panel_right = tk.Frame(frame_preview, bg="white")
        self.panel_right.pack(side="right", fill="both", expand=True, padx=5, pady=5)

        # Label สำหรับใส่รูป
        self.lbl_img1 = tk.Label(self.panel_left, text="[รูป A]", bg="white")
        self.lbl_img1.pack(expand=True)
        self.lbl_info1 = tk.Label(self.panel_left, text="", bg="white", fg="gray")
        self.lbl_info1.pack(side="bottom")

        self.lbl_img2 = tk.Label(self.panel_right, text="[รูป B]", bg="white")
        self.lbl_img2.pack(expand=True)
        self.lbl_info2 = tk.Label(self.panel_right, text="", bg="white", fg="gray")
        self.lbl_info2.pack(side="bottom")

        # ตัวแปรระบบ
        self.folder_path = ""
        self.model = None
        self.image_cache = {} # เก็บรูปไว้ในแรมจะได้ไม่โหลดซ้ำ

    def browse_folder(self):
        folder = filedialog.askdirectory()
        if folder:
            self.folder_path = folder
            self.lbl_status.config(text=f"Folder: {os.path.basename(folder)}", fg="black")
            self.btn_start.config(state=tk.NORMAL)
            # เคลียร์ตารางเก่า
            for item in self.tree.get_children():
                self.tree.delete(item)

    def start_thread(self):
        self.btn_start.config(state=tk.DISABLED, text="⏳ กำลังสแกน...")
        threading.Thread(target=self.process_images).start()

    def process_images(self):
        try:
            if self.model is None:
                self.lbl_status.config(text="กำลังโหลดโมเดล AI (ครั้งแรกนานหน่อย)...")
                self.model = SentenceTransformer('clip-ViT-B-32')

            self.lbl_status.config(text="กำลังอ่านรูปภาพ...")
            files = sorted(os.listdir(self.folder_path))
            image_files = [f for f in files if f.lower().endswith(('.png', '.jpg', '.jpeg'))]

            embeddings = []
            valid_files = []

            # แปลงรูป
            for idx, filename in enumerate(image_files):
                if idx % 5 == 0: 
                    self.lbl_status.config(text=f"กำลังแปลงภาพ {idx+1}/{len(image_files)}...")
                try:
                    path = os.path.join(self.folder_path, filename)
                    img = Image.open(path)
                    emb = self.model.encode(img)
                    embeddings.append(emb)
                    valid_files.append(filename)
                except:
                    continue

            # เปรียบเทียบ
            self.lbl_status.config(text="กำลังจับคู่เปรียบเทียบ...")
            scores = util.cos_sim(embeddings, embeddings)
            
            threshold = 95.0 # เกณฑ์ขั้นต่ำ
            count = 0

            # ล้างตารางก่อนใส่ใหม่
            for item in self.tree.get_children():
                self.tree.delete(item)

            # จับคู่
            for i in range(len(valid_files)):
                for j in range(i + 1, len(valid_files)):
                    score = scores[i][j].item() * 100
                    if score > threshold:
                        # เพิ่มลงตาราง
                        self.tree.insert("", "end", values=(f"{score:.2f}", valid_files[i], valid_files[j]))
                        count += 1
            
            self.lbl_status.config(text=f"✅ เสร็จสิ้น! เจอคู่ซ้ำทั้งหมด {count} คู่")
            self.btn_start.config(state=tk.NORMAL, text="🚀 เริ่มสแกนใหม่")

        except Exception as e:
            self.lbl_status.config(text=f"Error: {e}")
            self.btn_start.config(state=tk.NORMAL, text="🚀 เริ่มสแกน")

    def on_select_row(self, event):
        # ฟังก์ชันแสดงรูปเมื่อคลิกที่ตาราง
        selected_item = self.tree.selection()
        if not selected_item: return

        item = self.tree.item(selected_item)
        file1_name = item['values'][1]
        file2_name = item['values'][2]

        # โหลดรูปมาแสดง
        self.show_preview(file1_name, self.lbl_img1, self.lbl_info1)
        self.show_preview(file2_name, self.lbl_img2, self.lbl_info2)

    def show_preview(self, filename, label_img, label_info):
        try:
            path = os.path.join(self.folder_path, filename)
            
            # เปิดรูปและย่อให้พอดีช่อง (Thumbnail)
            img = Image.open(path)
            img.thumbnail((300, 300)) # ย่อรูป
            photo = ImageTk.PhotoImage(img)

            # เก็บ reference ไว้กันรูปหาย (สำคัญใน tkinter)
            label_img.config(image=photo)
            label_img.image = photo
            
            # แสดงข้อมูลขนาดไฟล์
            size_mb = os.path.getsize(path) / (1024 * 1024)
            label_info.config(text=f"{filename}\n({size_mb:.2f} MB)")
            
        except Exception as e:
            print(e)

    def on_double_click(self, event):
        # ดับเบิ้ลคลิกเพื่อเปิดไฟล์จริง
        selected_item = self.tree.selection()
        if not selected_item: return
        
        item = self.tree.item(selected_item)
        # เช็คว่าคลิกโดนคอลัมน์ไหน (แต่นี้เอาแบบง่าย เปิดรูปแรกก่อน)
        filename = item['values'][1] 
        path = os.path.join(self.folder_path, filename)
        
        # คำสั่งเปิดไฟล์ตาม OS (Mac ใช้ 'open')
        if platform.system() == 'Darwin':       # macOS
            subprocess.call(('open', path))
        elif platform.system() == 'Windows':    # Windows
            os.startfile(path)
        else:                                   # Linux
            subprocess.call(('xdg-open', path))

if __name__ == "__main__":
    root = tk.Tk()
    app = VisualDuplicateFinder(root)
    root.mainloop()