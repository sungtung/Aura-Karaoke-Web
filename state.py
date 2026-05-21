# state.py - Global state management for Aura Karaoke Web App

class KaraokeState:
    def __init__(self):
        self.queue = []            # list of dict: {videoId, title, author, thumbnail, url}
        self.current_song = None   # dict of current playing song
        self.playback_status = "stopped"  # "playing", "paused", "stopped"
        
        self.volume = 100
        
        # Admin / Mobile tracking
        self.search_panel_open = False
        
    def enqueue(self, item: dict):
        self.queue.append(item)
        
    def get_queue(self) -> list:
        return self.queue
        
    def move_queue(self, index: int, direction: str):
        if not (0 <= index < len(self.queue)): return
        item = self.queue.pop(index)
        if direction == "up":
            new_idx = max(0, index - 1)
        else:
            new_idx = min(len(self.queue), index + 1)
        self.queue.insert(new_idx, item)
        
    def remove_queue(self, index: int):
        if 0 <= index < len(self.queue):
            self.queue.pop(index)
            
    def pop_next(self) -> dict | None:
        if self.queue:
            return self.queue.pop(0)
        return None

# Global instance
app_state = KaraokeState()
