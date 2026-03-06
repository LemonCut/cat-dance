import pyaudio
import wave
import asyncio
from shazamio import Shazam
import os
import json
import threading
import requests
import librosa
import subprocess
import csv
import glob
from video_controller import VideoPlayer

# Set environment variable for ALSA
os.environ['PA_ALSA_PLUGHW'] = '1'

# Load configuration from a JSON file
def load_config():
    dir_path = os.path.dirname(os.path.abspath(__file__))
    config_path = os.path.join(dir_path, 'config.json')
    with open(config_path, 'r') as config_file:
        return json.load(config_file)

config = load_config()

def ensure_audio_folder():
    """Ensure the audio folder exists."""
    script_dir = os.path.dirname(os.path.abspath(__file__))
    audio_dir = os.path.join(script_dir, 'audio')
    os.makedirs(audio_dir, exist_ok=True)
    return audio_dir

def list_audio_devices():
    audio = pyaudio.PyAudio()
    info = audio.get_host_api_info_by_index(0)
    num_devices = info.get('deviceCount')
    devices = []
    for i in range(num_devices):
        device_info = audio.get_device_info_by_host_api_device_index(0, i)
        devices.append((i, device_info['name'], device_info['maxInputChannels']))
    audio.terminate()
    return devices

def select_input_device():
    devices = list_audio_devices()
    if not devices:
        print("No audio devices found.")
        return None
    suitable_devices = [i for i, name, channels in devices if channels >= config['audio']['channels']]
    if suitable_devices:
        return suitable_devices[0]
    else:
        print("No suitable input device found with the required number of channels.")
        print("Available devices:")
        for i, name, channels in devices:
            print(f"Device {i}: {name}, Channels: {channels}")
        return None

def record_audio():
    form_1 = getattr(pyaudio, config['audio']['format'])
    chans = config['audio']['channels']
    samp_rate = config['audio']['sample_rate']
    chunk = config['audio']['chunk_size']
    record_secs = config['audio']['record_seconds']

    audio_dir = ensure_audio_folder()
    wav_output_filename = os.path.join(audio_dir, 'shazam.wav')

    audio = pyaudio.PyAudio()
    try:
        stream = audio.open(
            format=form_1,
            rate=samp_rate,
            channels=chans,
            input=True,
            frames_per_buffer=chunk
        )
    except OSError as e:
        print(f"Error opening audio stream: {e}")
        audio.terminate()
        return None

    frames = []

    try:
        for _ in range(int((samp_rate / chunk) * record_secs)):
            data = stream.read(chunk)
            frames.append(data)
    except IOError as e:
        print(f"Error recording audio: {e}")
    finally:
        stream.stop_stream()
        stream.close()
        audio.terminate()

    wavefile = wave.open(wav_output_filename, 'wb')
    wavefile.setnchannels(chans)
    wavefile.setsampwidth(audio.get_sample_size(form_1))
    wavefile.setframerate(samp_rate)
    wavefile.writeframes(b''.join(frames))
    wavefile.close()

    return wav_output_filename

def validate_device_channels(device_index, required_channels):
    audio = pyaudio.PyAudio()
    device_info = audio.get_device_info_by_index(device_index)
    audio.terminate()
    return device_info['maxInputChannels'] >= required_channels

async def recognize_song(wav_file):
    shazam = Shazam()
    max_retries = config['network']['retry_count']
    for attempt in range(max_retries):
        try:
            return await shazam.recognize(wav_file)
        except Exception as e:
            print(f"Failed to recognize the song. Retrying... (Attempt {attempt + 1}/{max_retries})")
            await asyncio.sleep(config['network']['retry_delay'])
    print("Max retry attempts reached. Could not recognize the song.")
    return None

def create_blurred_background(image_path, screen_width, screen_height, blur_strength):
    pass

def calculate_brightness(image):
    pass

def update_images():
    pass

async def update_gui(result):
    global last_track_title, last_artist_name, video_player
    if 'track' in result:
        track_title = result['track']['title']
        artist_name = result['track']['subtitle']
        track_id = result['track']['key']
        bpm = 'N/A'
        if (track_title != last_track_title or artist_name != last_artist_name):
            last_track_title = track_title
            last_artist_name = artist_name
            # Try to get preview URL if available
            try:
                if 'hub' in result['track'] and 'actions' in result['track']['hub'] and len(result['track']['hub']['actions']) > 1:
                    preview_url = result['track']['hub']['actions'][1]['uri']
                    bpm = get_bpm(preview_url)
                    # Update video player with BPM
                    if video_player and isinstance(bpm, (int, float)):
                        video_player.update_bpm(bpm)
            except (KeyError, IndexError, TypeError):
                pass
            print(f"{track_title} - {artist_name} (ID: {track_id}, BPM: {bpm})")
            # Update video player with song info
            if video_player:
                video_player.update_song_info(track_title, artist_name)
    else:
        print("Could not recognize the song.")


def get_bpm(preview_url):
    audio_dir = ensure_audio_folder()
    preview_m4a = os.path.join(audio_dir, 'preview.m4a')
    preview_wav = os.path.join(audio_dir, 'preview.wav')
    
    download_audio(preview_url, preview_m4a)
    # Convert M4A to WAV using ffmpeg to avoid librosa warnings
    subprocess.run(['ffmpeg', '-i', preview_m4a, '-q:a', '9', '-y', preview_wav], 
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    y, sr = librosa.load(preview_wav)
    tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
    bpm = round(tempo[0])
    return bpm


def download_audio(audio_url, save_path):
    # print(f"Starting download: {save_path}...")
    try:
        with requests.get(audio_url, stream=True) as r:
            r.raise_for_status() # Check for HTTP errors (404, 500, etc.)
            
            with open(save_path, 'wb') as f:
                for chunk in r.iter_content(chunk_size=8192):
                    if chunk: # filter out keep-alive new chunks
                        f.write(chunk)
                        
        # print("Download complete!")
        
    except Exception as e:
        print(f"An error occurred: {e}")


def run_recognition_loop():
    while True:
        asyncio.run(update_song_information())

def start_recognition_thread():
    thread = threading.Thread(target=run_recognition_loop)
    thread.daemon = True
    thread.start()

async def update_song_information():
    wav_file = record_audio()
    if wav_file is not None:
        result = await recognize_song(wav_file)
        if result:
            await update_gui(result)

def load_video_bpm_mapping():
    """Load video BPM mappings from vid_bpm.csv."""
    script_dir = os.path.dirname(os.path.abspath(__file__))
    csv_path = os.path.join(script_dir, 'vid_bpm.csv')
    videos_dir = os.path.join(script_dir, 'videos')
    
    # Read BPM mappings from CSV
    bpm_map = {}
    try:
        with open(csv_path, 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                video_name = row['video']
                bpm = int(row['bpm'])
                bpm_map[video_name] = bpm
    except Exception as e:
        print(f"Error reading vid_bpm.csv: {e}")
        return None
    
    # Find all videos and map to their BPMs
    video_files = glob.glob(os.path.join(videos_dir, '*.mp4'))
    videos_dict = {}
    
    for video_path in video_files:
        video_name = os.path.splitext(os.path.basename(video_path))[0]
        # if bpm_map.get(video_name) != 100:
        #     continue
        bpm = bpm_map.get(video_name, 100)  # Default to 100 if not in CSV
        videos_dict[video_path] = bpm
        print(f"Loaded: {video_name} (BPM: {bpm})")
    
    return videos_dict if videos_dict else None

# Initialize and start the recognition loop
last_track_title = ""
last_artist_name = ""
video_player = None

# Load all videos with their BPMs
videos_dict = load_video_bpm_mapping()

if videos_dict:
    print(f"\nStarting video player with {len(videos_dict)} videos...")
    start_recognition_thread()
    
    # Create and run video player (this will block until window is closed)
    video_player = VideoPlayer(videos_dict)
    video_player.run()
else:
    print("No videos found. Running song recognition only...")
    start_recognition_thread()
    
    try:
        while True:
            asyncio.run(asyncio.sleep(1))
    except KeyboardInterrupt:
        print("\nStopping song recognition...")
