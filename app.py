import streamlit as st
import asyncio
import edge_tts
import requests
import json
import os
import urllib.parse
from google import genai
from moviepy.editor import ImageClip, AudioFileClip, concatenate_videoclips

st.set_page_config(page_title="AI Story Video Maker", layout="centered")
st.title("🎬 AI Pembuat Video Cerita Otomatis")
st.write("Cukup tulis ide cerita Anda, AI akan membuatkan gambar, suara narator, dan video jadinya.")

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
    - "visual_prompt": deskripsi gambar singkat dalam bahasa Inggris (maksimal 8 kata saja, tanpa tanda baca).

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
    kata_pendek = " ".join(kata_bersih.split()[:8])
    encoded_prompt = urllib.parse.quote(kata_pendek)
    bagian_url = ["https:", "", "image.pollinations.ai", "prompt", encoded_prompt]
    url = "/".join(bagian_url) + f"?width={width}&height={height}&nologo=true"
    response = requests.get(url, timeout=60)
    if response.status_code == 200:
        with open(output_file, "wb") as f:
            f.write(response.content)
        return True
    return False

if st.button("🚀 Buat Video Sekarang", type="primary"):
    if not api_key:
        st.error("Harap masukkan Gemini API Key terlebih dahulu!")
    elif not cerita_input.strip():
        st.error("Harap tulis ide cerita terlebih dahulu!")
    else:
        if "Portrait" in format_video:
            width, height = 720, 1280
        else:
            width, height = 1280, 720

        os.makedirs("temp_assets", exist_ok=True)
        client = genai.Client(api_key=api_key)

        try:
            with st.status("Sedang memproses video otomatis...", expanded=True) as status:
                st.write("1️⃣ Menyusun naskah & adegan dengan AI...")
                adegan_list = pecah_cerita_ke_adegan(client, cerita_input)

                klip_video = []
                for idx, item in enumerate(adegan_list):
                    st.write(f"2️⃣ Membuat suara & gambar untuk Adegan {idx + 1} dari {len(adegan_list)}...")
                    audio_path = f"temp_assets/audio_{idx}.mp3"
                    img_path = f"temp_assets/img_{idx}.jpg"

                    asyncio.run(buat_audio(item["narasi"], audio_path, voice_code))

                    sukses_gambar = unduh_gambar_ai(item["visual_prompt"], width, height, img_path)
                    if not sukses_gambar:
                        st.warning(f"Gagal mengunduh gambar adegan {idx + 1}, melewati adegan ini.")
                        continue

                    audio_clip = AudioFileClip(audio_path)
                    img_clip = ImageClip(img_path).set_duration(audio_clip.duration)
                    video_adegan = img_clip.set_audio(audio_clip)
                    klip_video.append(video_adegan)

                st.write("3️⃣ Menggabungkan semua adegan menjadi video MP4...")
                video_akhir = concatenate_videoclips(klip_video, method="compose")
                output_video = "hasil_video_ai.mp4"
                video_akhir.write_videofile(output_video, fps=24, codec="libx264", audio_codec="aac", logger=None)

                status.update(label="✅ Video berhasil dibuat!", state="complete", expanded=False)

            st.video(output_video)
            with open(output_video, "rb") as file:
                st.download_button(
                    label="⬇️ Unduh Video MP4",
                    data=file,
                    file_name="cerita_ai.mp4",
                    mime="video/mp4"
                )

        except Exception as e:
            st.error(f"Terjadi kesalahan: {e}")
