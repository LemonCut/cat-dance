import tkinter as tk
from PIL import Image, ImageTk
import cv2
import threading
import time
import random
import os

class VideoPlayer:
    def __init__(self, videos_dict, default_bpm=100):
        """
        Initialize the video player with speed control based on BPM.
        
        Args:
            videos_dict: Dictionary mapping video paths to their base BPM
            default_bpm: Default BPM if not found in dict (default: 100)
        """
        self.threshhold = 0.7
        self.videos_dict = videos_dict
        self.video_list = list(videos_dict.keys())
        self.default_bpm = default_bpm
        self.current_bpm = default_bpm
        self.running = False
        self.paused = False
        self.switch_interval = random.uniform(7, 15)
        self.last_switch_time = time.time()
        
        # Select initial video
        self.current_video_path = random.choice(self.video_list)
        self.base_bpm = videos_dict[self.current_video_path]
        
        # Video capture
        self.cap = cv2.VideoCapture(self.current_video_path)
        self.fps = self.cap.get(cv2.CAP_PROP_FPS)
        if self.fps == 0:
            self.fps = 30
        
        # GUI setup
        self.root = tk.Tk()
        self.root.title("Cat Dance - BPM Synced Video Player")
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        
        # Status bar at top
        self.status_frame = tk.Frame(self.root, bg='black')
        self.status_frame.pack(fill=tk.X, side=tk.TOP)
        
        self.bpm_label = tk.Label(
            self.status_frame, 
            text=f"BPM: {self.current_bpm} | Speed: 1.0x",
            font=("Arial", 14),
            bg='black',
            fg='white',
            padx=10,
            pady=5
        )
        self.bpm_label.pack(side=tk.LEFT)
        
        self.song_label = tk.Label(
            self.status_frame,
            text="No song detected",
            font=("Arial", 12),
            bg='black',
            fg='white',
            padx=10,
            pady=5
        )
        self.song_label.pack(side=tk.RIGHT)
        
        # Video display
        self.video_label = tk.Label(self.root)
        self.video_label.pack()
        
        # Set delay
        speed_multiplier = self.current_bpm / self.base_bpm
        if speed_multiplier < self.threshhold:
            speed_multiplier *= 2
        self.delay = (1.0 / self.fps) / speed_multiplier

        # Start video playback thread
        self.running = True
        self.video_thread = threading.Thread(target=self._play_video, daemon=True)
        self.video_thread.start()
    
    def _switch_video(self):
        """Switch to a random different video."""
        # Choose a different video from the list
        available_videos = [v for v in self.video_list if v != self.current_video_path]
        if not available_videos:
            return  # Only one video, can't switch
        
        self.current_video_path = random.choice(available_videos)
        self.base_bpm = self.videos_dict[self.current_video_path]
        
        # Release old capture and open new one
        self.cap.release()
        self.cap = cv2.VideoCapture(self.current_video_path)
        self.fps = self.cap.get(cv2.CAP_PROP_FPS)
        if self.fps == 0:
            self.fps = 30
        
        # Reset switch timer
        self.switch_interval = random.uniform(7, 15)
        self.last_switch_time = time.time()
        
        self.update_bpm(self.current_bpm)

        print(f"Switched to: {os.path.basename(self.current_video_path)} (Base BPM: {self.base_bpm})")
    
    def _play_video(self):
        """Play video in a loop with speed adjusted to BPM."""
        while self.running:
            if self.paused:
                time.sleep(0.1)
                continue
            
            # Check if it's time to switch videos
            if time.time() - self.last_switch_time >= self.switch_interval:
                self._switch_video()
            
            ret, frame = self.cap.read()
            
            # Loop current video
            if not ret:
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                continue
            
            # Convert frame from BGR to RGB
            frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            
            # Convert to PIL Image
            img = Image.fromarray(frame)
            
            # Resize to fit window (optional)
            # img = img.resize((576, 1024), Image.Resampling.LANCZOS)
            
            # Convert to PhotoImage
            photo = ImageTk.PhotoImage(image=img)
            
            # Update label
            self.video_label.configure(image=photo)
            self.video_label.image = photo  # Keep a reference
            
            # Calculate delay based on BPM speed multiplier
            # speed_multiplier = self.current_bpm / self.base_bpm
            # if speed_multiplier < self.threshhold:
            #     speed_multiplier *= 2
            # delay = (1.0 / self.fps) / speed_multiplier
            
            time.sleep(max(0.001, self.delay))  # Minimum delay to prevent freezing
    
    def get_base_bpm(self):
        """Get the current video's base BPM."""
        return self.base_bpm
    
    def update_bpm(self, bpm):
        """Update the current BPM and adjust playback speed."""
        if bpm and bpm > 0:
            self.current_bpm = bpm
            speed_multiplier = self.current_bpm / self.base_bpm
            if speed_multiplier < self.threshhold:
                speed_multiplier *= 2
            self.delay = (1.0 / self.fps) / speed_multiplier
            self.bpm_label.configure(
                text=f"BPM: {self.current_bpm} | Speed: {speed_multiplier:.2f}x"
            )
    
    def update_song_info(self, title, artist):
        """Update the currently playing song information."""
        self.song_label.configure(text=f"{title} - {artist}")
    
    def on_closing(self):
        """Clean up resources when closing the window."""
        self.running = False
        self.cap.release()
        self.root.destroy()
    
    def run(self):
        """Start the TKinter main loop."""
        self.root.mainloop()
