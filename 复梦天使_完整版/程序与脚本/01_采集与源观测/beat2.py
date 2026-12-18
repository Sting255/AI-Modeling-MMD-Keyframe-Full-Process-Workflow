import numpy as np
flux = np.load(r"E:\MMD\pose\onset.npy")
fps = 22050/512
# refine tempo around 156.6 bpm using comb scoring
best=None
for bpm in np.arange(150.0,164.0,0.02):
    period = 60/bpm*fps
    # score: sum of flux at beat positions for best phase
    n = int(len(flux)/period)
    scores=[]
    for ph in np.linspace(0,period,24,endpoint=False):
        idx = (ph + np.arange(n)*period).astype(int)
        idx = idx[idx<len(flux)]
        scores.append(flux[idx].mean())
    s=max(scores)
    if best is None or s>best[0]: best=(s,bpm,np.linspace(0,period,24,endpoint=False)[int(np.argmax(scores))])
score,bpm,phase = best
print("BPM", round(bpm,2), "phase sec", round(phase/fps,3), "score", round(float(score),3))
period = 60/bpm*fps
n = int((len(flux)-phase)/period)
beats = phase + np.arange(n)*period
times = beats/fps
print("beats", len(times), "first", np.round(times[:6],3), "last", np.round(times[-3:],3))
np.save(r"E:\MMD\pose\beats.npy", times)
# energy envelope per 2 bars to find sections
x = np.load(r"E:\MMD\pose\onset.npy")
# loudness from audio instead
