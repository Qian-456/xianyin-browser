"""Conservative mono playback subtraction, not a full acoustic echo canceller."""
import time
import numpy as np


class PlaybackReference:
    def __init__(self):
        self.pcm = bytearray()
        self.last = None

    def written(self, data):
        now = time.monotonic()
        if self.last is not None and now-self.last > .65:
            self.pcm.clear()
        self.last = now
        self.pcm.extend(data)
        del self.pcm[:-28800]  # 600 ms of actual 24 kHz output

    def clean(self, frame):
        # One 40 ms 16 kHz microphone packet. Never gate on playback alone.
        if self.last is None or time.monotonic()-self.last > .65 or len(self.pcm)<1920:
            return frame
        mic = np.frombuffer(frame,dtype='<i2').astype(np.float32)
        mic -= mic.mean()
        energy = float(mic @ mic)
        if energy < 32**2 * len(mic):
            return frame
        raw = np.frombuffer(self.pcm,dtype='<i2',count=len(self.pcm)//2).astype(np.float32)
        best = .88
        echo = None
        for phase in range(3):
            count = (len(raw)-phase)//3
            if count*2<len(mic):
                continue
            triplets = raw[phase:phase+3*count].reshape(-1,3)
            ref = np.empty(count*2,dtype=np.float32)
            ref[::2] = triplets[:,0]
            ref[1::2] = (triplets[:,1]+triplets[:,2])*.5
            # Normalized correlation across possible speaker/device delays.
            sums = np.cumsum(np.r_[0.,ref*ref],dtype=np.float64)
            n = len(mic)
            powers = sums[n:]-sums[:-n]
            cross = np.correlate(ref,mic,mode='valid')
            scores = np.abs(cross)/np.sqrt(energy*np.maximum(powers,1.))
            pos = int(scores.argmax())
            if scores[pos]>best and powers[pos]>n*64**2:
                best = scores[pos]
                echo = ref[pos:pos+n] * float(cross[pos]/powers[pos])
        if echo is None:
            return frame
        return np.clip(mic-echo,-32768,32767).astype('<i2').tobytes()
