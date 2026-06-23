import requests
from mutagen.mp3 import MP3
from io import BytesIO

url = "http://192.168.10.3/192_168_10_5/20260621/DIALDESK_20260621-231228_918080367643_IDC61177-all.mp3"

response = requests.get(url, timeout=30)

audio = MP3(BytesIO(response.content))

print("Duration:", round(audio.info.length))