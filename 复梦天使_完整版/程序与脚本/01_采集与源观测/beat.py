import subprocess, numpy as np, json, pathlib
src = r"E:\MMD\动作参考\ReDreaming Angel 复梦天使丨兔宝的舞蹈学习计划_35683241822.mp4"
ff  = r"C:\Users\USER\AppData\Local\Programs\ffmpeg\bin\ffmpeg.exe"
sr  = 22050
raw = subprocess.run([ff,"-v","error","-i",src,"-ac","1","-ar",str(sr),"-f","f32le","-"],
                     capture_output=True, check=True).stdout
x = np.frombuffer(raw, dtype=np.float32)
print("samples", len(x), "sec", round(len(x)/sr,2))
hop = 512; win = 2048
frames = 1 + (len(x)-win)//hop
win_fn = np.hanning(win)
spec = np.empty((frames, win//2+1), dtype=np.float32)
for i in range(frames):
    seg = x[i*hop:i*hop+win]*win_fn
    spec[i] = np.abs(np.fft.rfft(seg))
logspec = np.log1p(10*spec)
flux = np.maximum(0, np.diff(logspec, axis=0)).sum(axis=1)
flux = np.concatenate([[0], flux])
flux = flux - np.convolve(flux, np.ones(43)/43, mode="same")
flux = np.maximum(flux, 0)
fps = sr/hop
# onset envelope autocorrelation -> tempo
ac = np.correlate(flux, flux, mode="full")[len(flux)-1:]
lags = np.arange(len(ac))
bpm_lo, bpm_hi = 70, 180
lo = int(60/bpm_hi*fps); hi = int(60/bpm_lo*fps)
best = lo + np.argmax(ac[lo:hi])
print("tempo candidate bpm", round(60*fps/best,2), "lag", best)
for mult in (0.5, 2):
    print("  alt bpm", round(60*fps/(best*mult),2))
np.save(r"E:\MMD\pose\onset.npy", flux)
print("fps env", round(fps,2))
