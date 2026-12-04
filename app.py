import streamlit as st
import asyncio
import edge_tts
import requests
import json
import os
import time
import random
import urllib.parse
from PIL import Image
import numpy as np
from google import genai
from moviepy.editor import VideoClip, AudioFileClip, concatenate_videoclips

st.set_page_config(page_title="AI Story Video Maker", layout="centered")
st.title("🎬 AI Pembuat Video Cerita Otomatis (Full HD + Motion)")
st.write("Cukup tulis ide cerita Anda, AI akan membuatkan gambar tajam Full HD, gerakan halus, dan suara narator.")

api_key = st.text_input("Masukkan Gemini API Key Anda:", type="password", help="Dapatkan gratis di https://google.com")

format_video = st.radio(
    "Pilih Orientasi Video:",
    ["Portrait 9:16 (TikTok / Reels / Shorts)", "Landscape 16:9 (YouTube)"],
    horizontal=True
)

suara_pilihan = st.selectbox(
    "Pilih Suara Narator:",
    ["id-ID-GadisNeural (Perempuan)", "id-ID-ArdiNeural (Laki-laki)"]
)
voice_code = suara_pilihan.split(" ")[0]

cerita_input = st.text_area(
    "Tulis Ide Cerita atau Naskah Singkat:",
    placeholder="Contoh: Kisah misteri seorang pendaki yang tersesat di hutan berkabut...",
    height=150
)

async def buat_audio(teks, output_file, voice):
    communicate = edge_tts.Communicate(teks, voice)
    await communicate.save(output_file)

def pecah_cerita_ke_adegan(client, cerita):
    prompt = f"""
    Ubah cerita berikut menjadi 4 sampai 5 adegan video pendek.
    Berikan output HANYA dalam format JSON array valid tanpa markdown atau teks tambahan.
    Setiap objek dalam array harus memiliki 2 kunci:
    - "narasi": kalimat narasi bahasa Indonesia yang menarik (maksimal 2 kalimat).
    - "visual_prompt": deskripsi gambar tajam dan fotorealistik dalam bahasa Inggris (maksimal 10 kata saja, tanpa tanda baca).

    Cerita: {cerita}
    """
    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
    )
    hasil_teks = response.text.strip()
    if hasil_teks.startswith("```json"):
        hasil_teks = hasil_teks[7:-3].strip()
    elif hasil_teks.startswith("```"):
        hasil_teks = hasil_teks[3:-3].strip()
    return json.loads(hasil_teks)

def unduh_gambar_ai(prompt_inggris, width, height, output_file):
    kata_bersih = "".join(c if c.isalnum() or c == " " else " " for c in prompt_inggris)
    kata_pendek = " ".join(kata_bersih.split()[:10]) + " sharp focus high quality"
    encoded_prompt = urllib.parse.quote(kata_pendek)
    bagian_url = ["https:", "", "image.pollinations.ai", "prompt", encoded_prompt]
    
    # Mencoba hingga 3 kali dengan seed acak berbeda jika server sibuk
    for percobaan in range(3):
        seed_acak = random.randint(1, 999999)
        url = "/".join(bagian_url) + f"?width={width}&height={height}&seed={seed_acak}&nologo=true"
        try:
            response = requests.get(url, timeout=90)
            if response.status_code == 200 and len(response.content) > 5000:
                with open(output_file, "wb") as f:
                    f.write(response.content)
                return True
        except Exception:
            pass
        time.sleep(3)
    return False

def buat_klip_zoom(img_path, durasi, target_w, target_h, zoom_in=True):
    img_asli = Image.open(img_path).convert("RGB")
    img_asli = img_asli.resize((target_w, target_h), Image.Resampling.LANCZOS)

    def make_frame(t):
        progres = t / durasi if durasi > 0 else 0
        skala = 1.0 + (0.12 * progres) if zoom_in else 1.12 - (0.12 * progres)
        lebar_baru = int(target_w * skala)
        tinggi_baru = int(target_h * skala)
        img_zoom = img_asli.resize((lebar_baru, tinggi_baru), Image.Resampling.BILINEAR)
        kiri = (lebar_baru - target_w) // 2
        atas = (tinggi_baru - target_h) // 2
        img_crop = img_zoom.crop((kiri, atas, kiri + target_w, atas + target_h))
        return np.array(img_crop)

    return VideoClip(make_frame, duration=durasi)

if st.button("🚀 Buat Video Sekarang", type="primary"):
    if not api_key:
        st.error("Harap masukkan Gemini API Key terlebih dahulu!")
    elif not cerita_input.strip():
        st.error("Harap tulis ide cerita terlebih dahulu!")
    else:
        if "Portrait" in format_video:
            width, height = 1080, 1920
        else:
            width, height = 1920, 1080

        os.makedirs("temp_assets", exist_ok=True)
        client = genai.Client(api_key=api_key)

        try:
            with st.status("Sedang memproses video Full HD + efek gerak...", expanded=True) as status:
                st.write("1️⃣ Menyusun naskah & adegan dengan AI...")
                adegan_list = pecah_cerita_ke_adegan(client, cerita_input)

                klip_video = []
                for idx, item in enumerate(adegan_list):
                    st.write(f"2️⃣ Membuat suara & gambar HD untuk Adegan {idx + 1} dari {len(adegan_list)}...")
                    audio_path = f"temp_assets/audio_{idx}.mp3"
                    img_path = f"temp_assets/img_{idx}.jpg"

                    asyncio.run(buat_audio(item["narasi"], audio_path, voice_code))

                    sukses_gambar = unduh_gambar_ai(item["visual_prompt"], width, height, img_path)
                    if not sukses_gambar:
                        st.warning(f"Adegan {idx + 1} dilewati karena server gambar penuh.")
                        continue

                    audio_clip = AudioFileClip(audio_path)
                    arah_zoom = (idx % 2 == 0)
                    img_clip = buat_klip_zoom(img_path, audio_clip.duration, width, height, zoom_in=arah_zoom)
                    video_adegan = img_clip.set_audio(audio_clip)
                    klip_video.append(video_adegan)
                    time.sleep(2)

                if not klip_video:
                    st.error("Semua gambar gagal diunduh karena server AI sedang padat. Silakan coba klik Buat Video lagi.")
                else:
                    st.write("3️⃣ Merender semua adegan menjadi video Full HD MP4...")
                    video_akhir = concatenate_videoclips(klip_video, method="compose")
                    output_video = "hasil_video_hd.mp4"
                    video_akhir.write_videofile(output_video, fps=24, codec="libx264", audio_codec="aac", bitrate="5000k", logger=None)

                    status.update(label="✅ Video Full HD berhasil dibuat!", state="complete", expanded=False)

                    st.video(output_video)
                    with open(output_video, "rb") as file:
                        st.download_button(
                            label="⬇️ Unduh Video Full HD (MP4)",
                            data=file,
                            file_name="cerita_ai_hd.mp4",
                            mime="video/mp4"
                        )

        except Exception as e:
            st.error(f"Terjadi kesalahan: {e}")
