import os
import time
import json
import requests
import pymysql
from pymysql.err import MySQLError
from collections import deque
import pygame
import threading

# Setup pygame
pygame.mixer.init()
SOUND_FILE = "passed.wav"
SOUND_ENABLED = True

# Log file
RFID_FOLDER = os.path.join(os.getcwd(), 'SSRU_GATE_IN_API')
RFID_FILE_PATH = os.path.join(RFID_FOLDER, 'rfidsin.txt')
if not os.path.exists(RFID_FOLDER):
    os.makedirs(RFID_FOLDER)
if not os.path.exists(RFID_FILE_PATH):
    open(RFID_FILE_PATH, 'w').close()

# Serial → ชื่อเครื่อง + id mapping
serialMap = {
    '370-23-17-0840': { 'name': 'เครื่อง 1', 'id': 1 },
    '370-23-17-0648': { 'name': 'เครื่อง 2', 'id': 2 },
    '370-23-17-1207': { 'name': 'เครื่อง 3', 'id': 3 },
}

# Sound queue
sound_queue = deque()
is_playing = False
last_log = ""
DJANGO_URL = 'http://27.254.134.124:8001/api/rfidAPI/'

def play_sound():
    global is_playing
    if is_playing:
        return
    if sound_queue:
        sid = sound_queue.popleft()
        print(f"▶️ เล่นเสียงสำหรับ id: {sid}")
        if SOUND_ENABLED and SOUND_FILE:
            is_playing = True
            pygame.mixer.music.load(SOUND_FILE)
            pygame.mixer.music.play()
            while pygame.mixer.music.get_busy():
                time.sleep(0.1)
            is_playing = False
        else:
            print("🔊 (Beep!)")

def connect_db():
    try:
        return pymysql.connect(
            host="27.254.134.124",
            user="ssrurufi",
            password="Ssrurufi#2568",
            database="ssru_student_db",
            charset='utf8mb4',
            cursorclass=pymysql.cursors.Cursor
        )
    except MySQLError as e:
        print(f"❌ เชื่อมต่อ DB ผิดพลาด: {e}")
        return None

def rfid_scanned(rfid, serial):
    device = serialMap.get(serial, { 'name': serial, 'id': 0 })
    deviceName = device['name']
    scannerId = device['id']
    scanTime = time.strftime("%Y-%m-%d %H:%M:%S")

    try:
        with open(RFID_FILE_PATH, 'r', encoding='utf-8') as f:
            existing = f.read()
    except Exception as e:
        existing = ''
        print("[File Error] อ่านไฟล์ไม่ได้:", e)

    if rfid in existing:
        print(f"🔁 RFID ซ้ำในไฟล์: {rfid} จาก {deviceName}")
        return

    with open(RFID_FILE_PATH, 'a', encoding='utf-8') as f:
        f.write(f"{scanTime} - {rfid} จาก {deviceName}\n")

    payload = {
        "scanner_type": "in",
        "scanner_id": scannerId,
        "tags": [{"epc": rfid}],
        "serial": serial
    }
    try:
        response = requests.post(DJANGO_URL, json=payload, timeout=5)
        print(f"✅ ส่งไป Django สำเร็จ: {response.json()}")
    except Exception as e:
        print("❌ ส่งไป Django ล้มเหลว:", e)

def check_database():
    global last_log
    conn = connect_db()
    if not conn:
        return

    new_event = False
    try:
        with conn.cursor() as cursor:
            # ตรวจสอบเสียง
            cursor.execute("SELECT id FROM api_person WHERE verified1 = 1 AND read_flag = 0")
            rows_sound = cursor.fetchall()
            for (sid,) in rows_sound:
                print(f"🔊 id: {sid} ▶️ เข้า queue เสียง")
                sound_queue.append(sid)
                cursor.execute("UPDATE api_person SET read_flag = 1 WHERE id = %s", (sid,))
                new_event = True

            if rows_sound:
                play_sound()

            # สำหรับตรวจสอบไฟ
            # cursor.execute("SELECT id FROM api_person WHERE verified1 = 1 AND read_light = 0")
            # rows_light = cursor.fetchall()
            # for (sid,) in rows_light:
            #     print(f"💡 id: {sid} ▶️ เปิดไฟ")
            #     cursor.execute("UPDATE api_person SET read_light = 1 WHERE id = %s", (sid,))
            #     new_event = True

            conn.commit()
            if not new_event:
                msg = "⏸️ ไม่มีข้อมูลใหม่"
                if last_log != msg:
                    print(msg)
                    last_log = msg
    except Exception as e:
        print(f"❌ ตรวจสอบ DB ผิดพลาด: {e}")
    finally:
        conn.close()

# Loop
stop_flag = False
def start_loop(interval=1):
    def loop():
        while not stop_flag:
            check_database()
            time.sleep(interval)
    t = threading.Thread(target=loop)
    t.start()
    return t

def stop_loop():
    global stop_flag
    stop_flag = True

if __name__ == "__main__":
    start_loop()